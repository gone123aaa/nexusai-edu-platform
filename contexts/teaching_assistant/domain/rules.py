import hashlib
import json
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

from contexts.teaching_assistant.domain.models import (
    DocumentChunk,
    MarkdownSection,
    RetrievedChunk,
    SourceItem,
    StudentWeaknessProfile,
)

DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 50
MAX_SOURCE_TITLE_LENGTH = 60
MAX_SOURCE_SNIPPET_LENGTH = 200

_HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_FENCE_RE = re.compile(r"^[ \t]*(```+|~~~+)")
_VIDEO_ID_RE = re.compile(r"videoId\s*`\s*([A-Za-z0-9_-]+)\s*`")
_NUMBER_PREFIX_RE = re.compile(r"^\s*\d+(?:\.\d+)*[.、]?\s+")
_WEAKNESS_QUESTION_MARKERS = (
    "薄弱点",
    "薄弱环节",
    "薄弱",
    "错题",
    "容易出错",
    "易错点",
    "弱项",
    "学情",
)
MAX_WEAKNESS_CONTEXT_CHARS = 1200


def looks_like_weakness_question(question: str) -> bool:
    """Detect whether a student is explicitly asking to review their weak points."""
    normalized = (question or "").strip()
    if not normalized:
        return False
    return any(marker in normalized for marker in _WEAKNESS_QUESTION_MARKERS)


def format_weakness_context(profile: StudentWeaknessProfile) -> str:
    """Render a compact, bounded tutoring reference block from a student's weakness profile."""
    if not profile.has_data:
        return ""

    lines: list[str] = ["[学员近期薄弱画像（仅作教学侧重参考，非课件事实）]"]
    if profile.weak_courses:
        lines.append("薄弱课程（正确率 < 60%）：")
        for course in profile.weak_courses:
            title = course.course_title or course.course_id
            lines.append(
                f"- {title}：正确率 {course.accuracy * 100:.1f}%"
                f"（错 {course.wrong_count}/{course.graded_count} 题）"
            )
    if profile.recent_wrong_questions:
        lines.append("近期典型错题：")
        for idx, item in enumerate(profile.recent_wrong_questions, start=1):
            entry = f"{idx}. {item.stem}"
            if item.feedback:
                entry += f"（批改反馈：{item.feedback}）"
            lines.append(entry)

    text = "\n".join(lines)
    if len(text) <= MAX_WEAKNESS_CONTEXT_CHARS:
        return text
    return text[: MAX_WEAKNESS_CONTEXT_CHARS - 1].rstrip() + "…"


def build_weakness_retrieval_query(profile: StudentWeaknessProfile) -> str | None:
    """Build a courseware retrieval query from recent wrong questions or weak courses."""
    if not profile.has_data:
        return None
    parts: list[str] = []
    for item in profile.recent_wrong_questions[:2]:
        if item.stem.strip():
            parts.append(item.stem.strip())
    if not parts:
        for course in profile.weak_courses[:2]:
            label = course.course_title.strip()
            if label:
                parts.append(label)
    if not parts:
        return None
    return " ".join(parts)


@dataclass(slots=True)
class _HeadingNode:
    level: int
    title: str
    body_start: int
    video_id: str | None = None


def normalize_markdown(markdown: str) -> str:
    """Normalize BOM and line endings without changing character content."""

    return markdown.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def extract_video_id(text: str) -> str | None:
    """Extract the first videoId from a source-video blockquote line."""

    for line in text.splitlines():
        if "来源视频" not in line:
            continue
        match = _VIDEO_ID_RE.search(line)
        if match is not None:
            return match.group(1)
    return None


def display_source_title(heading_path: tuple[str, ...], doc_name: str) -> str:
    """Build a display title from the deepest heading, falling back to the file name."""

    candidate = ""
    for heading in reversed(heading_path):
        stripped = _NUMBER_PREFIX_RE.sub("", heading.strip()).strip()
        if stripped:
            candidate = " ".join(stripped.split())
            break

    title = candidate or doc_name.strip()
    if len(title) <= MAX_SOURCE_TITLE_LENGTH:
        return title
    return title[: MAX_SOURCE_TITLE_LENGTH - 1].rstrip() + "…"


def select_relevant_chunks(
    chunks: Iterable[RetrievedChunk],
    *,
    score_threshold: float,
    top_k: int,
) -> tuple[RetrievedChunk, ...]:
    """Keep chunks at or above the threshold and return the strongest top-k."""

    if top_k <= 0:
        raise ValueError("top_k must be positive")
    if not 0 <= score_threshold <= 1:
        raise ValueError("score_threshold must be between 0 and 1")

    ranked: list[RetrievedChunk] = []
    for item in chunks:
        score = float(item.score)
        if not math.isfinite(score):
            score = 0.0
        score = min(1.0, max(0.0, score))
        if score >= score_threshold:
            ranked.append(RetrievedChunk(chunk=item.chunk, score=score))

    ranked.sort(key=lambda item: (-item.score, item.chunk.chunk_id))
    return tuple(ranked[:top_k])


def to_source_item(retrieved: RetrievedChunk) -> SourceItem:
    """Convert a retrieved chunk to the frozen API source structure."""

    snippet = " ".join(retrieved.chunk.text.split())
    return SourceItem(
        title=display_source_title(retrieved.chunk.heading_path, retrieved.chunk.doc_name),
        snippet=snippet[:MAX_SOURCE_SNIPPET_LENGTH],
        score=retrieved.score,
        doc_name=retrieved.chunk.doc_name,
        heading_path=retrieved.chunk.heading_path,
        chunk_id=retrieved.chunk.chunk_id,
        video_id=retrieved.chunk.video_id,
        doc_id=retrieved.chunk.doc_id,
        page=retrieved.chunk.page,
    )


def split_markdown_sections(markdown: str) -> list[MarkdownSection]:
    """Split Markdown into heading-delimited sections and inherit H2 video ids."""

    normalized = normalize_markdown(markdown)
    sections: list[MarkdownSection] = []
    stack: list[_HeadingNode] = []
    fence_marker: str | None = None
    offset = 0

    for line in normalized.splitlines(keepends=True):
        content = line.rstrip("\n")
        fence_match = _FENCE_RE.match(content)
        if fence_match is not None:
            marker = fence_match.group(1)
            if fence_marker is None:
                fence_marker = marker[0]
            elif marker[0] == fence_marker:
                fence_marker = None
            offset += len(line)
            continue

        if fence_marker is not None:
            offset += len(line)
            continue

        heading_match = _HEADING_RE.match(content)
        if heading_match is None:
            offset += len(line)
            continue

        if stack:
            _finalize_heading(stack[-1], normalized, offset, sections, stack)

        level = len(heading_match.group(1))
        title = heading_match.group(2).strip()
        while stack and stack[-1].level >= level:
            stack.pop()
        stack.append(_HeadingNode(level=level, title=title, body_start=offset + len(line)))
        offset += len(line)

    if stack:
        _finalize_heading(stack[-1], normalized, len(normalized), sections, stack)

    return sections


def _finalize_heading(
    node: _HeadingNode,
    source: str,
    body_end: int,
    sections: list[MarkdownSection],
    stack: list[_HeadingNode],
) -> None:
    raw_text = source[node.body_start : body_end]
    text = raw_text.strip()
    if not text:
        return

    leading_whitespace = len(raw_text) - len(raw_text.lstrip())
    node.video_id = extract_video_id(text)
    inherited_video_id = next(
        (candidate.video_id for candidate in reversed(stack) if candidate.video_id is not None),
        None,
    )
    sections.append(
        MarkdownSection(
            heading_path=tuple(candidate.title for candidate in stack),
            text=text,
            char_start=node.body_start + leading_whitespace,
            video_id=node.video_id or inherited_video_id,
        )
    )


def chunk_markdown(
    markdown: str,
    doc_name: str,
    *,
    max_chars: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    """Create deterministic chunks using fixed-width windows and adjacent overlap."""

    if not doc_name.strip():
        raise ValueError("doc_name must not be empty")
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap < 0 or overlap >= max_chars:
        raise ValueError("overlap must be non-negative and smaller than max_chars")

    chunks: list[DocumentChunk] = []
    for section in split_markdown_sections(markdown):
        start = 0
        while start < len(section.text):
            end = min(start + max_chars, len(section.text))
            text = section.text[start:end]
            char_start = section.char_start + start
            chunks.append(
                DocumentChunk(
                    chunk_id=_build_chunk_id(doc_name, section.heading_path, char_start, text),
                    doc_name=doc_name,
                    heading_path=section.heading_path,
                    video_id=section.video_id,
                    text=text,
                    char_start=char_start,
                )
            )
            if end == len(section.text):
                break
            start = end - overlap

    return chunks


def _build_chunk_id(
    doc_name: str,
    heading_path: tuple[str, ...],
    char_start: int,
    text: str,
) -> str:
    payload = json.dumps(
        {
            "docName": doc_name,
            "headingPath": heading_path,
            "charStart": char_start,
            "text": text,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]
