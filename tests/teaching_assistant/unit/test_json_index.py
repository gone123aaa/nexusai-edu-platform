import json
from pathlib import Path

import pytest

from contexts.teaching_assistant.domain.models import DocumentChunk
from contexts.teaching_assistant.infrastructure.json_index import (
    JsonKnowledgeRetriever,
    build_json_index,
)


class _StubEmbeddings:
    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.vectors[text] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.vectors[text]


def _chunk(chunk_id: str, text: str) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        doc_name="transformer.md",
        heading_path=("课程", chunk_id),
        video_id=f"video-{chunk_id}",
        text=text,
        char_start=0,
    )


def test_json_index_builds_and_retrieves_by_cosine_similarity(tmp_path: Path) -> None:
    chunks = [
        _chunk("a", "注意力"),
        _chunk("b", "编码器"),
        _chunk("c", "无关"),
    ]
    embeddings = _StubEmbeddings(
        {
            "课程\na\n注意力": [1.0, 0.0],
            "课程\nb\n编码器": [0.8, 0.6],
            "课程\nc\n无关": [-1.0, 0.0],
            "注意力是什么": [1.0, 0.0],
        }
    )
    index_path = tmp_path / "index.json"

    build_json_index(chunks, embeddings, index_path)
    retriever = JsonKnowledgeRetriever(index_path, embeddings)
    results = retriever.search("注意力是什么", top_k=2)

    assert [item.chunk.chunk_id for item in results] == ["a", "b"]
    assert [item.score for item in results] == pytest.approx([1.0, 0.8])
    assert results[0].chunk.video_id == "video-a"
    stored = json.loads(index_path.read_text(encoding="utf-8"))
    assert stored["version"] == 1
    assert [item["chunkId"] for item in stored["items"]] == ["a", "b", "c"]


def test_json_index_missing_file_and_invalid_top_k_fail(tmp_path: Path) -> None:
    retriever = JsonKnowledgeRetriever(tmp_path / "missing.json", _StubEmbeddings({}))

    with pytest.raises(FileNotFoundError):
        retriever.search("问题", top_k=1)
    with pytest.raises(ValueError):
        retriever.search("问题", top_k=0)
