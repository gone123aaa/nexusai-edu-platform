import json

import pytest

from contexts.sales_assistant.domain.models import FaqChunk
from contexts.sales_assistant.infrastructure.faq_index import (
    JsonFaqIndexRetriever,
    build_faq_index,
)
from shared.common.exception.base import InternalError


class FixedEmbeddings:
    def __init__(self, documents: list[list[float]], query: list[float]) -> None:
        self.documents = documents
        self.query = query
        self.requests: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.requests.append(list(texts))
        return list(self.documents)

    def embed_query(self, text: str) -> list[float]:
        return list(self.query)


CHUNKS = (
    FaqChunk("faq-a", "怎么报名？", ("报名与入学", "怎么报名？"), "报名分三步。"),
    FaqChunk("faq-b", "学习周期？", ("学习方式", "学习周期？"), "取决于投入时间。"),
)


def _write_index(tmp_path, embeddings: FixedEmbeddings) -> object:
    index = build_faq_index(CHUNKS, embeddings)
    path = tmp_path / "sales_faq_index.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return path


def test_build_index_embeds_each_chunk_with_stable_fields() -> None:
    embeddings = FixedEmbeddings([[1.0, 0.0], [0.0, 1.0]], [1.0, 0.0])

    index = build_faq_index(CHUNKS, embeddings)

    assert index["version"] == 1
    assert [entry["faqId"] for entry in index["chunks"]] == ["faq-a", "faq-b"]
    assert index["chunks"][0]["headingPath"] == ["报名与入学", "怎么报名？"]
    assert index["chunks"][0]["vector"] == [1.0, 0.0]
    assert embeddings.requests == [["怎么报名？\n报名分三步。", "学习周期？\n取决于投入时间。"]]


def test_search_ranks_by_cosine_and_respects_top_k(tmp_path) -> None:
    embeddings = FixedEmbeddings([[1.0, 0.0], [0.0, 1.0]], [1.0, 0.0])
    path = _write_index(tmp_path, embeddings)
    retriever = JsonFaqIndexRetriever(path, embeddings)

    hits = retriever.search("怎么报名", top_k=1)

    assert len(hits) == 1
    assert hits[0].faq_id == "faq-a"
    assert hits[0].title == "怎么报名？"
    assert hits[0].snippet == "报名分三步。"
    assert hits[0].score == 1.0


def test_search_clamps_negative_cosine_to_zero(tmp_path) -> None:
    chunks = (FaqChunk("faq-c", "反例", ("方向", "反例"), "与查询相反。"),)
    embeddings = FixedEmbeddings([[-1.0, 0.0]], [1.0, 0.0])
    index = build_faq_index(chunks, embeddings)
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

    hits = JsonFaqIndexRetriever(path, embeddings).search("查询", top_k=3)

    assert hits[0].score == 0.0


def test_search_truncates_snippet_to_800_characters(tmp_path) -> None:
    long_text = "长" * 900
    chunks = (FaqChunk("faq-long", "长条目", ("章节", "长条目"), long_text),)
    embeddings = FixedEmbeddings([[1.0]], [1.0])
    index = build_faq_index(chunks, embeddings)
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

    hits = JsonFaqIndexRetriever(path, embeddings).search("长条目")

    assert len(hits[0].snippet) == 800


def test_search_keeps_long_faq_body_up_to_800_characters(tmp_path) -> None:
    long_text = "多" * 600
    chunks = (FaqChunk("faq-long", "长条目", ("章节", "长条目"), long_text),)
    embeddings = FixedEmbeddings([[1.0]], [1.0])
    index = build_faq_index(chunks, embeddings)
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

    hits = JsonFaqIndexRetriever(path, embeddings).search("长条目")

    assert hits[0].snippet == long_text
    assert len(hits[0].snippet) == 600


def test_search_returns_empty_for_empty_index(tmp_path) -> None:
    embeddings = FixedEmbeddings([], [1.0])
    index = build_faq_index((), embeddings)
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

    assert JsonFaqIndexRetriever(path, embeddings).search("任意问题") == []


def test_missing_index_raises_internal_error(tmp_path) -> None:
    retriever = JsonFaqIndexRetriever(tmp_path / "missing.json", FixedEmbeddings([], [1.0]))

    with pytest.raises(InternalError):
        retriever.search("任意问题")


def test_invalid_index_raises_internal_error(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(InternalError):
        JsonFaqIndexRetriever(path, FixedEmbeddings([], [1.0])).search("任意问题")
