"""Local JSON FAQ vector index (D-18 default implementation).

The offline script `scripts/sales_build_faq_index.py` writes this file; the
runtime retriever embeds the query and ranks chunks by cosine similarity. Milvus
Lite remains an optional adapter behind the same port.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from contexts.sales_assistant.domain.models import FaqChunk, FaqHit
from shared.common.exception.base import InternalError
from shared.infrastructure.embeddings import EmbeddingsPort

INDEX_VERSION = 1
SNIPPET_LIMIT = 200


def build_faq_index(
    chunks: Sequence[FaqChunk],
    embeddings: EmbeddingsPort,
    *,
    version: int = INDEX_VERSION,
) -> dict[str, Any]:
    """Embed FAQ chunks and build the JSON payload written by the offline task."""
    texts = [f"{chunk.title}\n{chunk.text}" for chunk in chunks]
    vectors = embeddings.embed_documents(texts) if texts else []
    return {
        "version": version,
        "chunks": [
            {
                "faqId": chunk.faq_id,
                "title": chunk.title,
                "headingPath": list(chunk.heading_path),
                "text": chunk.text,
                "vector": [float(value) for value in vector],
            }
            for chunk, vector in zip(chunks, vectors, strict=True)
        ],
    }


class JsonFaqIndexRetriever:
    """FaqRetrieverPort implementation over the local JSON index."""

    def __init__(self, path: str | Path, embeddings: EmbeddingsPort) -> None:
        self._path = Path(path)
        self._embeddings = embeddings
        self._cached_mtime_ns: int | None = None
        self._chunks: list[dict[str, Any]] | None = None

    def search(self, query: str, *, top_k: int = 3) -> list[FaqHit]:
        chunks = self._load()
        if not chunks or top_k <= 0:
            return []
        query_vector = self._embeddings.embed_query(query)
        scored = [(_cosine(query_vector, entry["vector"]), entry) for entry in chunks]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            FaqHit(
                faq_id=str(entry["faqId"]),
                title=str(entry["title"]),
                snippet=_snippet(str(entry["text"])),
                score=max(0.0, score),
            )
            for score, entry in scored[:top_k]
        ]

    def _load(self) -> list[dict[str, Any]]:
        try:
            stat = self._path.stat()
            if self._chunks is not None and self._cached_mtime_ns == stat.st_mtime_ns:
                return self._chunks
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InternalError(
                "FAQ 索引加载失败，请先运行 scripts/sales_build_faq_index.py"
            ) from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("chunks"), list):
            raise InternalError("FAQ 索引格式不合法")
        self._cached_mtime_ns = stat.st_mtime_ns
        self._chunks = [entry for entry in payload["chunks"] if isinstance(entry, dict)]
        return self._chunks


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def _snippet(text: str) -> str:
    return " ".join(text.split())[:SNIPPET_LIMIT]
