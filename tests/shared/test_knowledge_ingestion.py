"""Unit tests for shared local PDF/Markdown knowledge ingestion and atomic indexing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from shared.infrastructure.config import Settings
from shared.infrastructure.embeddings import FakeEmbeddings
from shared.infrastructure.knowledge.chunking import (
    markdown_pages,
    split_markdown_for_knowledge,
    split_paginated_markdown,
    split_plain_markdown,
)
from shared.infrastructure.knowledge.index_publisher import (
    KnowledgeIndexPublisher,
    RemoveResult,
    resolve_index_path,
)

SEP = "-" * 48


class _FailingEmbeddings:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("模拟向量化崩溃")

    def embed_query(self, text: str) -> list[float]:
        raise RuntimeError("模拟向量化崩溃")


def _make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "embedding_provider": "fake",
        "knowledge_storage_dir": str(tmp_path / "knowledge"),
        "teaching_index_path": str(tmp_path / "teaching" / "vector_index.json"),
        "sales_faq_index_path": str(tmp_path / "sales_faq_index.json"),
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_markdown_pages_parses_strict_pagination_and_rejects_invalid() -> None:
    md = f"{{0}}\n{SEP}\n第一页内容\n\n{{1}}\n{SEP}\n第二页内容"
    pages = markdown_pages(md)
    assert pages == {1: "第一页内容", 2: "第二页内容"}

    with pytest.raises(ValueError, match="Missing Marker pagination"):
        markdown_pages("没有分页符的内容")

    with pytest.raises(ValueError, match="Missing Marker pagination"):
        markdown_pages(f"前导正文\n{{0}}\n{SEP}\n第一页")

    with pytest.raises(ValueError, match="Invalid Marker pagination"):
        markdown_pages(f"{{1}}\n{SEP}\n第二页\n{{0}}\n{SEP}\n第一页")


def test_split_paginated_markdown_preserves_page_and_marks_unverifiable_unknown() -> None:
    md = (
        f"无法核实页码的前导说明\n"
        f"{{0}}\n{SEP}\n第一页关于注意力机制的讲解。\n"
        f"{{1}}\n{SEP}\n第二页关于残差连接的讲解。\n"
        f"{{5}}\n{SEP}\n超出总页数的段落。"
    )
    chunks = split_paginated_markdown(
        md,
        doc_name="transformer.pdf",
        doc_id="doc-sha-1",
        pdf_pages=2,
        chunk_size=500,
        chunk_overlap=80,
    )
    assert [c.page for c in chunks] == [0, 1, 2, 0]
    assert chunks[0].heading_path == ("transformer.pdf", "未知页码")
    assert chunks[1].heading_path == ("transformer.pdf", "第 1 页")
    assert chunks[2].heading_path == ("transformer.pdf", "第 2 页")
    assert chunks[3].heading_path == ("transformer.pdf", "未知页码")
    for chunk in chunks:
        assert chunk.doc_id == "doc-sha-1"
        assert chunk.doc_name == "transformer.pdf"
        assert chunk.char_end == chunk.char_start + len(chunk.text)
        assert len(chunk.chunk_id) == 64


def test_split_paginated_markdown_long_page_respects_size_and_overlap() -> None:
    long_page = "。".join(f"第{i}条核心知识要点需要牢记" for i in range(80))
    md = f"{{0}}\n{SEP}\n{long_page}"
    chunks = split_paginated_markdown(
        md,
        doc_name="long.pdf",
        doc_id="doc-long",
        pdf_pages=1,
        chunk_size=500,
        chunk_overlap=80,
    )
    assert len(chunks) >= 2
    assert all(c.page == 1 for c in chunks)
    assert all(len(c.text) <= 500 for c in chunks)
    # Adjacent chunks should share overlapping tail characters
    assert chunks[0].text[-20:] in chunks[1].text


def test_split_plain_markdown_and_dispatcher_for_direct_md_upload() -> None:
    md = "# 课程介绍\n\n## 报名须知\n支持零基础学习，提供助教答疑。"
    chunks = split_plain_markdown(md, doc_name="guide.md", doc_id="md-1")
    assert len(chunks) == 1
    assert chunks[0].page is None
    assert chunks[0].heading_path == ("课程介绍", "报名须知")

    # Direct .md upload that already contains Marker pagination still uses page-aware splitting
    paginated_md = f"{{0}}\n{SEP}\n直接上传的分页稿件"
    dispatched = split_markdown_for_knowledge(
        paginated_md,
        doc_name="reviewed.md",
        doc_id="md-2",
        is_pdf=False,
    )
    assert len(dispatched) == 1
    assert dispatched[0].page == 1


def test_split_plain_markdown_keeps_bodyless_leaf_headings_without_duplicating_containers() -> None:
    md = (
        "# 架构分层\n\n"
        "## 核心组件\n"
        "### 组件A：负责基础抽象与协议定义\n"
        "### 组件B：负责第三方服务集成\n"
        "### 组件C：负责多步状态编排\n"
        "## 详细说明\n"
        "正文内容照常切分。\n"
        "### 末尾无正文条目：仅在标题行给出定义\n"
    )
    chunks = split_plain_markdown(md, doc_name="arch.md", doc_id="md-leaf")
    texts = [chunk.text for chunk in chunks]
    paths = [chunk.heading_path for chunk in chunks]

    # Container-only headings ("架构分层", "核心组件") must NOT create empty/duplicate chunks
    assert "架构分层" not in texts
    assert "核心组件" not in texts

    # Bodyless leaf headings (followed by sibling/higher heading or EOF) MUST be preserved
    assert texts == [
        "组件A：负责基础抽象与协议定义",
        "组件B：负责第三方服务集成",
        "组件C：负责多步状态编排",
        "正文内容照常切分。",
        "末尾无正文条目：仅在标题行给出定义",
    ]
    assert paths == [
        ("架构分层", "核心组件", "组件A：负责基础抽象与协议定义"),
        ("架构分层", "核心组件", "组件B：负责第三方服务集成"),
        ("架构分层", "核心组件", "组件C：负责多步状态编排"),
        ("架构分层", "详细说明"),
        ("架构分层", "详细说明", "末尾无正文条目：仅在标题行给出定义"),
    ]
    # Offsets remain monotonic for sibling expansion ordering
    assert [chunk.char_start for chunk in chunks] == sorted(chunk.char_start for chunk in chunks)


def test_publisher_idempotent_replace_and_failure_preserves_existing_index(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    embeddings = FakeEmbeddings()
    publisher = KnowledgeIndexPublisher(embeddings=embeddings, settings=settings)

    md_v1 = f"{{0}}\n{SEP}\n第1页：向量检索核心原理\n{{1}}\n{SEP}\n第2页：余弦相似度计算"
    res1 = publisher.publish(
        target="teaching",
        markdown=md_v1,
        doc_name="rag.pdf",
        doc_id="doc-rag-1",
        revision="rev1",
        is_pdf=True,
        pdf_pages=2,
    )
    assert res1.chunk_count == 2
    assert res1.total_chunks == 2
    assert res1.skipped_unchanged is False
    assert res1.chunks_path.is_file()
    assert res1.receipt_path.is_file()

    # Re-importing the exact same PDF is idempotent (no duplicate chunks)
    res2 = publisher.publish(
        target="teaching",
        markdown=md_v1,
        doc_name="rag.pdf",
        doc_id="doc-rag-1",
        revision="rev1",
        is_pdf=True,
        pdf_pages=2,
    )
    assert res2.skipped_unchanged is True
    assert res2.total_chunks == 2

    # Updating content with same filename replaces old chunks cleanly
    md_v2 = f"{{0}}\n{SEP}\n第1页：更新后的向量检索原理"
    res3 = publisher.publish(
        target="teaching",
        markdown=md_v2,
        doc_name="rag.pdf",
        doc_id="doc-rag-2",
        revision="rev2",
        is_pdf=True,
        pdf_pages=1,
    )
    assert res3.skipped_unchanged is False
    assert res3.chunk_count == 1
    assert res3.total_chunks == 1

    # Snapshot before failure
    before_failure = res3.index_path.read_text(encoding="utf-8")

    # Failing publish must leave existing active index completely untouched
    failing_publisher = KnowledgeIndexPublisher(
        embeddings=_FailingEmbeddings(),
        settings=settings,
    )
    with pytest.raises(RuntimeError, match="模拟向量化崩溃"):
        failing_publisher.publish(
            target="teaching",
            markdown=f"{{0}}\n{SEP}\n第1页：会失败的新文档",
            doc_name="broken.pdf",
            doc_id="doc-broken",
            revision="rev3",
            is_pdf=True,
            pdf_pages=1,
        )
    assert res3.index_path.read_text(encoding="utf-8") == before_failure


def test_publisher_supports_sales_target_and_bge_m3_index_isolation(tmp_path: Path) -> None:
    # Seed a legacy DashScope (1536-dim) sales FAQ index
    legacy_sales = tmp_path / "sales_faq_index.json"
    legacy_sales.write_text(
        json.dumps(
            {
                "version": 1,
                "embeddingProvider": "dashscope",
                "embeddingDim": 1536,
                "chunks": [
                    {
                        "faqId": "legacy-1",
                        "title": "旧FAQ",
                        "headingPath": ["旧FAQ"],
                        "text": "旧内容",
                        "vector": [0.1] * 1536,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    bge_settings = _make_settings(tmp_path, embedding_provider="bge_m3")
    resolved = resolve_index_path("sales", bge_settings)
    assert resolved.name == "sales_faq_index_bge_m3.json"

    publisher = KnowledgeIndexPublisher(
        embeddings=FakeEmbeddings(dimension=1024),
        settings=bge_settings,
        embedding_provider="bge_m3",
    )
    res = publisher.publish(
        target="sales",
        markdown="# 学费与分期\n支持12期免息分期，详询课程顾问。",
        doc_name="tuition.md",
        doc_id="sales-md-1",
        revision="rev-sales",
        is_pdf=False,
    )
    assert res.index_path == resolved
    payload = json.loads(resolved.read_text(encoding="utf-8"))
    assert payload["embeddingProvider"] == "bge_m3"
    assert payload["embeddingDim"] == 1024
    assert len(payload["chunks"]) == 1
    assert payload["chunks"][0]["docName"] == "tuition.md"


def test_publisher_keeps_sales_markdown_qa_entry_intact_up_to_1200_chars(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    publisher = KnowledgeIndexPublisher(
        embeddings=FakeEmbeddings(dimension=16),
        settings=settings,
        embedding_provider="fake",
    )
    long_body = "。".join(f"第{i}条VIP教学服务说明内容详情" for i in range(1, 55))
    assert 600 < len(long_body) < 1100
    markdown = f"### 你们有哪些教学服务？\n{long_body}\n"

    sales_res = publisher.publish(
        target="sales",
        markdown=markdown,
        doc_name="faq.md",
        doc_id="sales-qa-long",
        revision="rev-1",
        is_pdf=False,
    )
    assert sales_res.chunk_count == 1

    teaching_res = publisher.publish(
        target="teaching",
        markdown=markdown,
        doc_name="notes.md",
        doc_id="teaching-md-long",
        revision="rev-1",
        is_pdf=False,
    )
    assert teaching_res.chunk_count >= 2


def test_publisher_respects_configured_sales_faq_chunk_size(tmp_path: Path) -> None:
    long_body = "。".join(f"第{i}条VIP教学服务说明内容详情" for i in range(1, 55))
    assert 600 < len(long_body) < 1100
    markdown = f"### 你们有哪些教学服务？\n{long_body}\n"

    smaller_settings = _make_settings(tmp_path / "small", sales_faq_chunk_size=400)
    smaller_pub = KnowledgeIndexPublisher(
        embeddings=FakeEmbeddings(dimension=16),
        settings=smaller_settings,
        embedding_provider="fake",
    )
    smaller_res = smaller_pub.publish(
        target="sales",
        markdown=markdown,
        doc_name="faq.md",
        doc_id="sales-qa-small",
        revision="rev-small",
        is_pdf=False,
    )
    assert smaller_res.chunk_count >= 2

    larger_settings = _make_settings(tmp_path / "large", sales_faq_chunk_size=1500)
    larger_pub = KnowledgeIndexPublisher(
        embeddings=FakeEmbeddings(dimension=16),
        settings=larger_settings,
        embedding_provider="fake",
    )
    larger_res = larger_pub.publish(
        target="sales",
        markdown=markdown,
        doc_name="faq.md",
        doc_id="sales-qa-large",
        revision="rev-large",
        is_pdf=False,
    )
    assert larger_res.chunk_count == 1


def _publish_two_docs(publisher: KnowledgeIndexPublisher, target: str) -> tuple[str, str]:
    """Publish two docs to a target; return (doc_id_to_remove, doc_id_to_keep)."""
    for idx, (doc_id, needle) in enumerate(
        (("remove-me", "待删除文档独有内容XYZ"), ("keep-me", "需保留文档独有内容ABC")), start=1
    ):
        publisher.publish(
            target=target,  # type: ignore[arg-type]
            markdown=f"# 文档{idx}\n{needle}",
            doc_name=f"doc{idx}.md",
            doc_id=doc_id,
            revision=f"rev{idx}",
            is_pdf=False,
        )
    return "remove-me", "keep-me"


def test_remove_deletes_only_target_doc_from_teaching_index(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    publisher = KnowledgeIndexPublisher(embeddings=FakeEmbeddings(), settings=settings)
    remove_id, keep_id = _publish_two_docs(publisher, "teaching")
    index_path = resolve_index_path("teaching", settings)
    before = json.loads(index_path.read_text(encoding="utf-8"))
    assert len(before["items"]) == 2

    result = publisher.remove(target="teaching", doc_id=remove_id, doc_name="doc1.md")

    assert isinstance(result, RemoveResult)
    assert result.removed_chunks == 1
    assert result.remaining_chunks == 1
    assert result.index_path == index_path
    after = json.loads(index_path.read_text(encoding="utf-8"))
    assert after["version"] == 1
    assert len(after["items"]) == 1
    assert all(e["docId"] != remove_id for e in after["items"])
    assert any(e["docId"] == keep_id for e in after["items"])
    assert any("需保留文档独有内容ABC" in e["text"] for e in after["items"])


def test_remove_deletes_only_target_doc_from_sales_index(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    publisher = KnowledgeIndexPublisher(embeddings=FakeEmbeddings(), settings=settings)
    remove_id, keep_id = _publish_two_docs(publisher, "sales")
    index_path = resolve_index_path("sales", settings)

    result = publisher.remove(target="sales", doc_id=remove_id, doc_name="doc1.md")

    assert result.removed_chunks == 1
    assert result.remaining_chunks == 1
    after = json.loads(index_path.read_text(encoding="utf-8"))
    assert len(after["chunks"]) == 1
    assert all(e["docId"] != remove_id for e in after["chunks"])
    assert any(
        e["docId"] == keep_id and "需保留文档独有内容ABC" in e["text"] for e in after["chunks"]
    )


def test_remove_last_doc_keeps_valid_empty_index_and_missing_index_is_noop(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    publisher = KnowledgeIndexPublisher(embeddings=FakeEmbeddings(), settings=settings)

    # Missing index: no-op, never raises
    missing = publisher.remove(target="teaching", doc_id="ghost")
    assert missing.removed_chunks == 0
    assert missing.remaining_chunks == 0

    # Publish one doc then remove it: JSON file must survive with a legal empty structure
    publisher.publish(
        target="teaching",
        markdown="# 唯一文档\n这是最后一份文档的内容",
        doc_name="only.md",
        doc_id="only-id",
        revision="rev",
        is_pdf=False,
    )
    index_path = resolve_index_path("teaching", settings)
    result = publisher.remove(target="teaching", doc_id="only-id", doc_name="only.md")
    assert result.removed_chunks == 1
    assert result.remaining_chunks == 0
    assert index_path.is_file(), "删空最后一份文档时索引文件本身不得删除"
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert payload["embeddingProvider"] == "fake"
    assert payload["embeddingDim"] > 0
    assert payload["items"] == []
