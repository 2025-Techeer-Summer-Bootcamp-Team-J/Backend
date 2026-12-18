"""청크 분할과 검색 결과 형태 확인 (외부 API 없이 가짜 임베딩 사용)"""
import hashlib

from langchain_core.embeddings import Embeddings

from RAG.vector_store import CHUNK_OVERLAP, CHUNK_SIZE, ChunkStore, split_document


class FakeEmbeddings(Embeddings):
    """단어를 해시해 32차원 빈도 벡터로 만드는 결정적 가짜 임베딩"""

    def _vec(self, text):
        v = [0.0] * 32
        for w in text.split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 32] += 1.0
        return v

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


def test_split_makes_overlapping_chunks_with_source_metadata():
    text = " ".join(f"문장{i}번입니다." for i in range(300))
    parts = split_document("paper1", text, {"url": "http://x", "page": 3, "skip": None})

    assert len(parts) > 1
    assert all(len(chunk) <= CHUNK_SIZE for _, chunk, _ in parts)
    # 인접 청크는 겹침 구간을 공유한다
    assert parts[0][1][-CHUNK_OVERLAP:].split()[-1] in parts[1][1]
    _id, _chunk, meta = parts[1]
    assert _id == "paper1#1"
    assert meta == {"url": "http://x", "page": 3, "source_id": "paper1", "chunk_index": 1, "chunk_count": len(parts)}


def test_search_returns_top4_documents_nearest_first(tmp_path):
    store = ChunkStore(FakeEmbeddings(), path=str(tmp_path))
    store.add_document("a", "아토피 피부염 보습제 관리 방법 " * 5, {"disease_name": "아토피"})
    store.add_document("b", "여드름 압출 금지 세안 " * 5, {"disease_name": "여드름"})
    for i in range(4):
        store.add_document(f"n{i}", f"무관한 내용 {i} 가나다 라마바 " * 5)

    docs = store.search("아토피 피부염 보습제")

    assert len(docs) == 4
    assert docs[0].metadata["disease_name"] == "아토피"
    assert docs[0].metadata["source_id"] == "a"
    dists = [d.metadata["distance"] for d in docs]
    assert dists == sorted(dists)


def test_readding_same_document_does_not_duplicate(tmp_path):
    store = ChunkStore(FakeEmbeddings(), path=str(tmp_path))
    store.add_document("a", "아토피 관리 " * 100)
    count = store.col.count()
    store.add_document("a", "아토피 관리 " * 100)

    assert store.col.count() == count
