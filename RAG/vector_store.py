"""ChunkStore

문헌을 청크로 잘라 임베딩하고 Chroma(PersistentClient, 별도 서버 없음)에 적재한다.
검색은 Chroma의 HNSW 근사 최근접 탐색으로 상위 k개 청크를 가져온다.
임베딩 모델은 LangChain Embeddings 인터페이스를 구현하는 객체를 주입받는다.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List

import chromadb
from chromadb.config import Settings
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)

# 청크 800자: embedding-001 입력 한도(2048 토큰)에 여유 있고, 4건 합쳐도 3,200자라
# generator_service 의 컨텍스트 상한(4,000자) 안에 다 들어간다. 한 주제 단락이 대체로 한 청크에 담긴다.
CHUNK_SIZE = 800
# 겹침 100자(약 12%): 문장이 경계에서 잘려도 앞뒤 청크 한쪽에는 온전히 남기 위한 최소 값.
CHUNK_OVERLAP = 100

COLLECTION_NAME = "skin_chunks"
DEFAULT_PATH = "chroma_db"

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def split_document(source_id: str, text: str, metadata: Dict[str, Any] | None = None):
    """문서를 청크로 자르고 (id, 청크 텍스트, 출처 메타데이터) 목록을 반환한다."""
    # Chroma 메타데이터는 str/int/float/bool 만 허용하므로 None 은 뺀다
    base = {k: v for k, v in (metadata or {}).items() if v is not None}
    chunks = _splitter.split_text(text)
    return [
        (f"{source_id}#{i}", chunk, {**base, "source_id": source_id, "chunk_index": i, "chunk_count": len(chunks)})
        for i, chunk in enumerate(chunks)
    ]


class ChunkStore:
    """청크 단위 Chroma 벡터 스토어.

    Args:
        embedding: LangChain Embeddings 객체
        path: Chroma 저장 폴더 (기본: 환경 변수 CHROMA_PATH 또는 ./chroma_db)
    """

    def __init__(self, embedding: Embeddings, path: str | None = None) -> None:
        self.embedding = embedding
        client = chromadb.PersistentClient(
            path=path or os.getenv("CHROMA_PATH", DEFAULT_PATH),
            settings=Settings(anonymized_telemetry=False),
        )
        # 코사인 거리 HNSW 인덱스
        self.col = client.get_or_create_collection(COLLECTION_NAME, metadata={"hnsw:space": "cosine"})

    # ------------------------ 저장 ------------------------
    def add_document(self, source_id: str, text: str, metadata: Dict[str, Any] | None = None) -> int:
        """문서 하나를 청크로 잘라 적재한다. 같은 source_id 로 다시 넣으면 덮어쓴다."""
        parts = split_document(source_id, text, metadata)
        if not parts:
            return 0
        ids, chunks, metas = zip(*parts)
        self.col.upsert(
            ids=list(ids),
            documents=list(chunks),
            metadatas=list(metas),
            embeddings=self.embedding.embed_documents(list(chunks)),
        )
        logger.info("ChunkStore: %s 를 %d개 청크로 적재했습니다", source_id, len(chunks))
        return len(chunks)

    # ------------------------ 검색 ------------------------
    def search(self, query: str, k: int = 4) -> List[Document]:
        """쿼리와 가까운 청크 상위 k개를 가까운 순으로 반환한다 (metadata['distance'] = 코사인 거리)."""
        res = self.col.query(query_embeddings=[self.embedding.embed_query(query)], n_results=k)
        return [
            Document(page_content=text, metadata={**meta, "distance": dist})
            for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
        ]
