from pathlib import Path

import pytest

from contexts.teaching_assistant.domain.models import DocumentChunk, MarkdownSection
from contexts.teaching_assistant.domain.rules import (
    chunk_markdown,
    display_source_title,
    extract_video_id,
    split_markdown_sections,
)


def test_split_sections_tracks_hierarchy_video_inheritance_and_offsets() -> None:
    markdown = """# 课程

课程说明

## 第一节

> 来源视频：1、示例一（videoId `video-001`）

第一节正文

### 小节

小节正文

## 第二节

> 来源视频：2、示例二（videoId `video-002`）

第二节正文
"""

    sections = split_markdown_sections(markdown)

    assert [(section.heading_path, section.text, section.video_id) for section in sections] == [
        (("课程",), "课程说明", None),
        (
            ("课程", "第一节"),
            "> 来源视频：1、示例一（videoId `video-001`）\n\n第一节正文",
            "video-001",
        ),
        (("课程", "第一节", "小节"), "小节正文", "video-001"),
        (
            ("课程", "第二节"),
            "> 来源视频：2、示例二（videoId `video-002`）\n\n第二节正文",
            "video-002",
        ),
    ]
    for section in sections:
        assert markdown[section.char_start : section.char_start + len(section.text)] == section.text


def test_markdown_headings_inside_fenced_code_are_ignored() -> None:
    markdown = """# 课程

```markdown
## 这不是标题
```

正文
"""

    sections = split_markdown_sections(markdown)

    assert len(sections) == 1
    assert sections[0].heading_path == ("课程",)
    assert "## 这不是标题" in sections[0].text


def test_chunking_uses_800_chars_with_50_char_overlap() -> None:
    body = "知" * 900
    markdown = f"# 课程\n\n{body}\n"

    chunks = chunk_markdown(markdown, "lesson.md")

    assert [len(chunk.text) for chunk in chunks] == [800, 150]
    assert chunks[0].text[-50:] == chunks[1].text[:50]
    assert chunks[1].char_start == chunks[0].char_start + 750
    assert all(chunk.heading_path == ("课程",) for chunk in chunks)
    assert all(chunk.video_id is None for chunk in chunks)


def test_chunk_ids_are_stable_and_unique() -> None:
    markdown = "# 课程\n\n" + ("内容" * 500)

    first = chunk_markdown(markdown, "lesson.md")
    second = chunk_markdown(markdown, "lesson.md")

    assert first == second
    assert len({chunk.chunk_id for chunk in first}) == len(first)
    assert all(len(chunk.chunk_id) == 32 for chunk in first)


def test_bom_and_crlf_are_normalized() -> None:
    markdown = "\ufeff# 课程\r\n\r\n正文\r\n"

    sections = split_markdown_sections(markdown)

    assert sections == [MarkdownSection(("课程",), "正文", 6, None)]


@pytest.mark.parametrize(
    ("max_chars", "overlap"),
    [(0, 0), (800, -1), (800, 800)],
)
def test_invalid_chunk_parameters_raise_value_error(max_chars: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        chunk_markdown("# 课程\n\n正文", "lesson.md", max_chars=max_chars, overlap=overlap)


def test_extract_video_id_supports_source_line_and_returns_none_when_missing() -> None:
    assert extract_video_id("> 来源视频：1、课程（videoId `2038618646899777537`）") == (
        "2038618646899777537"
    )
    assert extract_video_id("普通正文，没有来源") is None


def test_source_title_strips_numbering_and_falls_back_to_doc_name() -> None:
    assert (
        display_source_title(
            ("第五模块：Transformer 热身赛", "6. Transformer", "6.1 为什么需要多头注意力"),
            "transformer.md",
        )
        == "为什么需要多头注意力"
    )
    assert display_source_title((), "transformer.md") == "transformer.md"

    long_title = "长" * 70
    result = display_source_title(("课程", long_title), "transformer.md")
    assert len(result) <= 60
    assert result.endswith("…")


def test_transformer_document_extracts_eight_video_ids() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    markdown = (repo_root / "data" / "docs" / "transformer.md").read_text(encoding="utf-8")

    chunks = chunk_markdown(markdown, "transformer.md")

    assert len({chunk.video_id for chunk in chunks if chunk.video_id is not None}) == 8
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert all(isinstance(chunk, DocumentChunk) for chunk in chunks)
    assert all(chunk.heading_path for chunk in chunks)
    assert all(len(chunk.text) <= 800 for chunk in chunks)
    assert all(display_source_title(chunk.heading_path, chunk.doc_name) for chunk in chunks)
