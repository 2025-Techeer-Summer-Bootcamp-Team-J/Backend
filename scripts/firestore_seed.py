"""초기 문서 적재 스크립트

seed_docs/*.txt 파일을 읽어 청크로 잘라 Chroma(ChunkStore)에 추가합니다.

실행 방법:
    export GEMINI_API_KEY=...
    python scripts/firestore_seed.py
"""
from __future__ import annotations

import glob
import os
import logging
from pathlib import Path

from langchain_google_genai import GoogleGenerativeAIEmbeddings  # type: ignore

# 내부 서비스 모듈 import 경로 추가
import sys
sys.path.append(str(Path(__file__).resolve().parents[1]))

from RAG.vector_store import ChunkStore  # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SEED_DIR = Path(__file__).resolve().parent / ".." / "seed_docs"


def main() -> None:
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise RuntimeError("GEMINI_API_KEY 환경 변수가 설정되어 있지 않습니다.")

    embeddings = GoogleGenerativeAIEmbeddings(model="models/embedding-001", google_api_key=gemini_key)
    store = ChunkStore(embedding=embeddings)

    txt_files = glob.glob(str(SEED_DIR / "*.txt"))
    if not txt_files:
        logger.warning("seed_docs 디렉터리에 txt 파일이 없습니다. 스킵합니다.")
        return

    # 파일 한 개씩 청크로 잘라 적재
    for path in txt_files:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        name = os.path.basename(path)
        store.add_document(name, text, {"filename": name})
    logger.info("%d개의 문서를 Chroma에 적재했습니다.", len(txt_files))


if __name__ == "__main__":
    main()
