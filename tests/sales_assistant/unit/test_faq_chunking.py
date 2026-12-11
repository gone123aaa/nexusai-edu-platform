from pathlib import Path

import pytest

from contexts.sales_assistant.domain import faq_chunking
from contexts.sales_assistant.domain.models import FaqChunk

MARKDOWN = """# 营销 FAQ

## 报名与入学

### 怎么报名？
<!-- faq-id: faq-enroll-01 -->
报名一般分为咨询、选课、开通账号三步。

### 可以试听吗？
<!-- faq-id: faq-enroll-02 -->
可以先和老师沟通试听安排，以老师提供的试听方式为准。

## 学习方式

### 课程是直播还是录播？
<!-- faq-id: faq-study-01 -->
课程形式以具体课程说明为准，建议报名前向老师确认。
"""


def test_chunk_faq_returns_one_chunk_per_question() -> None:
    chunks = faq_chunking.chunk_faq(MARKDOWN)

    assert [chunk.faq_id for chunk in chunks] == [
        "faq-enroll-01",
        "faq-enroll-02",
        "faq-study-01",
    ]
    assert isinstance(chunks[0], FaqChunk)
    assert chunks[0].title == "怎么报名？"
    assert chunks[0].heading_path == ("报名与入学", "怎么报名？")
    assert chunks[0].text == "报名一般分为咨询、选课、开通账号三步。"


def test_chunk_faq_removes_id_comment_from_text() -> None:
    chunks = faq_chunking.chunk_faq(MARKDOWN)
    assert "faq-id" not in chunks[0].text


def test_chunk_faq_fallback_id_is_stable() -> None:
    markdown = "## 报名\n\n### 怎么报名？\n\n先咨询老师。\n"

    first = faq_chunking.chunk_faq(markdown)
    second = faq_chunking.chunk_faq(markdown)

    assert first[0].faq_id == second[0].faq_id
    assert first[0].faq_id.startswith("faq-")


def test_chunk_faq_rejects_duplicate_ids() -> None:
    markdown = "### A\n<!-- faq-id: faq-x -->\n内容 A\n\n### B\n<!-- faq-id: faq-x -->\n内容 B\n"

    with pytest.raises(ValueError):
        faq_chunking.chunk_faq(markdown)


def test_chunk_faq_rejects_empty_body() -> None:
    with pytest.raises(ValueError):
        faq_chunking.chunk_faq("### 只有标题\n<!-- faq-id: faq-empty -->\n")


def test_chunk_faq_returns_empty_without_questions() -> None:
    assert faq_chunking.chunk_faq("") == ()
    assert faq_chunking.chunk_faq("# 只有标题\n") == ()


def test_chunk_faq_keeps_subheadings_in_body() -> None:
    markdown = "### Q\n<!-- faq-id: faq-q -->\n第一段\n\n#### 小标题\n细节\n"

    chunks = faq_chunking.chunk_faq(markdown)

    assert "#### 小标题" in chunks[0].text
    assert "细节" in chunks[0].text


def test_chunk_faq_normalizes_crlf() -> None:
    chunks = faq_chunking.chunk_faq("### Q\r\n<!-- faq-id: faq-q -->\r\n内容\r\n")

    assert chunks[0].text == "内容"


def test_real_faq_file_is_valid() -> None:
    path = Path(__file__).resolve().parents[3] / "data" / "faq" / "faq.md"
    chunks = faq_chunking.chunk_faq(path.read_text(encoding="utf-8"))

    assert len(chunks) >= 8
    assert len({chunk.faq_id for chunk in chunks}) == len(chunks)
    assert all(chunk.title for chunk in chunks)
    assert all(chunk.text for chunk in chunks)
    assert all(len(chunk.text) <= 400 for chunk in chunks)
