import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from contexts.teaching_assistant.domain.models import DocumentChunk, RetrievedChunk
from shared.infrastructure.embeddings import EmbeddingsPort

INDEX_VERSION = 1


class JsonKnowledgeRetriever:
    """Cosine-similarity retriever backed by a local JSON vector index."""

    def __init__(self, index_path: Path, embeddings: EmbeddingsPort) -> None:
        self._index_path = index_path
        self._embeddings = embeddings
        self._cached_mtime_ns: int | None = None
        self._cached_items: list[dict[str, Any]] = []

    def search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")

        items = self._load_items()
        if not items:
            return []

        query_vector = self._embeddings.embed_query(query)
        scored: list[RetrievedChunk] = []
        for item in items:
            vector = [float(value) for value in item["vector"]]
            score = max(0.0, _cosine_similarity(query_vector, vector))
            scored.append(
                RetrievedChunk(
                    chunk=DocumentChunk(
                        chunk_id=str(item["chunkId"]),
                        doc_name=str(item["docName"]),
                        heading_path=tuple(str(value) for value in item.get("headingPath", [])),
                        video_id=str(item["videoId"]) if item.get("videoId") is not None else None,
                        text=str(item["text"]),
                        char_start=int(item["charStart"]),
                        doc_id=str(item["docId"]) if item.get("docId") is not None else None,
                        page=int(item["page"]) if item.get("page") is not None else None,
                        char_end=(
                            int(item["charEnd"]) if item.get("charEnd") is not None else None
                        ),
                    ),
                    score=score,
                )
            )

        scored.sort(key=lambda item: (-item.score, item.chunk.chunk_id))
        return scored[:top_k]

    def _load_items(self) -> list[dict[str, Any]]:
        stat = self._index_path.stat()
        if self._cached_mtime_ns == stat.st_mtime_ns:
            return self._cached_items

        payload = json.loads(self._index_path.read_text(encoding="utf-8"))
        if payload.get("version") != INDEX_VERSION:
            raise ValueError("unsupported teaching index version")
        items = payload.get("items")
        if not isinstance(items, list):
            raise ValueError("teaching index items must be a list")

        self._cached_mtime_ns = stat.st_mtime_ns
        self._cached_items = items
        return items


def build_json_index(
    chunks: Sequence[DocumentChunk],
    embeddings: EmbeddingsPort,
    output_path: Path,
) -> None:
    """Rebuild the local teaching index atomically."""

    vectors = embeddings.embed_documents([_embedding_text(chunk) for chunk in chunks])
    if len(vectors) != len(chunks):
        raise ValueError("embedding count does not match chunk count")

    items = []
    for chunk, vector in zip(chunks, vectors, strict=True):
        if not vector:
            raise ValueError("embedding vector must not be empty")
        entry: dict[str, Any] = {
            "chunkId": chunk.chunk_id,
            "docName": chunk.doc_name,
            "headingPath": list(chunk.heading_path),
            "videoId": chunk.video_id,
            "text": chunk.text,
            "charStart": chunk.char_start,
            "vector": [float(value) for value in vector],
        }
        if chunk.doc_id is not None:
            entry["docId"] = chunk.doc_id
        if chunk.page is not None:
            entry["page"] = chunk.page
        if chunk.char_end is not None:
            entry["charEnd"] = chunk.char_end
        items.append(entry)

    payload = {"version": INDEX_VERSION, "items": items}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temporary_path.replace(output_path)


def _embedding_text(chunk: DocumentChunk) -> str:
    """Keep heading context in the vector while preserving raw snippet text."""

    return "\n".join((*chunk.heading_path, chunk.text))


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("embedding dimensions do not match")
    left_norm = math.sqrt(sum(float(value) ** 2 for value in left))
    right_norm = math.sqrt(sum(float(value) ** 2 for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(left, right, strict=True))
    return dot / (left_norm * right_norm)
