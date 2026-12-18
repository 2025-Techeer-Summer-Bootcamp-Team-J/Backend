"""기존 페이지 단위 문헌(Firestore `documents`)을 청크로 다시 잘라 Chroma에 적재하는 1회성 스크립트

같은 문서를 다시 돌려도 청크 ID가 같아 덮어쓰기라 중복되지 않는다.

실행 방법:
    export GEMINI_API_KEY=...
    export GOOGLE_APPLICATION_CREDENTIALS=...
    python scripts/reingest_chunks.py
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from langchain_google_genai import GoogleGenerativeAIEmbeddings  # type: ignore

# 내부 서비스 모듈 import 경로 추가
sys.path.append(str(Path(__file__).resolve().parents[1]))

from crud.firestore import get_firestore_client  # noqa: E402
from RAG.vector_store import ChunkStore  # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise RuntimeError("GEMINI_API_KEY 환경 변수가 설정되어 있지 않습니다.")

    store = ChunkStore(embedding=GoogleGenerativeAIEmbeddings(model="models/embedding-001", google_api_key=gemini_key))

    pages = chunks = 0
    # 페이지 문서 한 건씩 청크로 잘라 적재
    for snap in get_firestore_client().collection("documents").stream():
        data = snap.to_dict()
        chunks += store.add_document(snap.id, data.get("text", ""), data.get("metadata"))
        pages += 1
    logger.info("페이지 %d건 -> 청크 %d개 적재 완료", pages, chunks)


if __name__ == "__main__":
    main()
