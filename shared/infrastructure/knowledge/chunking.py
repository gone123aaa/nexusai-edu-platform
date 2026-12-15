"""Deterministic page-aware and heading-aware Markdown chunking for knowledge ingestion."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

DEFAULT_PDF_CHUNK_SIZE = 500
DEFAULT_PDF_CHUNK_OVERLAP = 80
DEFAULT_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", "。", "；", " ", "")

PAGE_RE = re.compile(r"(?m)^\{(\d+)\}(?:\r?\n)?-{48}[ \t]*\r?$")
_HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_FENCE_RE = re.compile(r"^[ \t]*(```+|~~~+)")


@dataclass(frozen=True, slots=True)
class KnowledgeChunk:
    """A deterministic chunk ready for local vectorization and atomic indexing."""

    chunk_id: str
    doc_id: str
    doc_name: str
    page: int | None
    char_start: int
    char_end: int
    text: str
    heading_path: tuple[str, ...] = ()
    review_status: str = "reviewed_markdown"


def has_marker_pagination(markdown: str) -> bool:
    """Return True when the Markdown contains at least one Marker page separator."""
    return PAGE_RE.search(markdown) is not None


def markdown_pages(markdown: str) -> dict[int, str]:
    """Parse strict Marker pagination into 1-based `{page_number: page_text}` mapping."""
    marks = list(PAGE_RE.finditer(markdown))
    if not marks or markdown[: marks[0].start()].strip():
        raise ValueError("Missing Marker pagination")
    labels = [int(mark[1]) for mark in marks]
    if any(previous >= current for previous, current in zip(labels, labels[1:], strict=False)):
        raise ValueError("Invalid Marker pagination")
    return {
        labels[i] + 1: markdown[
            mark.end() : marks[i + 1].start() if i + 1 < len(marks) else len(markdown)
        ].strip()
        for i, mark in enumerate(marks)
    }


def split_paginated_markdown(
    markdown: str,
    *,
    doc_name: str,
    doc_id: str,
    pdf_pages: int | None = None,
    chunk_size: int = DEFAULT_PDF_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_PDF_CHUNK_OVERLAP,
) -> list[KnowledgeChunk]:
    """Split Marker-paginated Markdown by page, preserving original PDF page numbers.

    Unverifiable or out-of-range page numbers are recorded as `page = 0` (unknown).
    """
    _validate_chunk_params(doc_name, doc_id, chunk_size, chunk_overlap)
    normalized = _normalize_markdown(markdown)

    sections: list[tuple[int, str]] = []
    page = 0
    start = 0
    for mark in PAGE_RE.finditer(normalized):
        sections.append((page, normalized[start : mark.start()].strip()))
        label = mark[1]
        page = int(label) + 1 if len(label) <= 9 else 0
        if pdf_pages is not None and page > pdf_pages:
            page = 0
        start = mark.end()
    sections.append((page, normalized[start:].strip()))

    chunks: list[KnowledgeChunk] = []
    for section_index, (section_page, section_text) in enumerate(sections):
        if not section_text:
            continue
        page_label = f"第 {section_page} 页" if section_page > 0 else "未知页码"
        for char_start, piece in _recursive_split_with_offsets(
            section_text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=DEFAULT_SEPARATORS,
        ):
            chunk_id = _build_chunk_id(doc_id, section_index, section_page, char_start, piece)
            chunks.append(
                KnowledgeChunk(
                    chunk_id=chunk_id,
                    doc_id=doc_id,
                    doc_name=doc_name,
                    page=section_page,
                    char_start=char_start,
                    char_end=char_start + len(piece),
                    text=piece,
                    heading_path=(doc_name, page_label),
                    review_status="reviewed_markdown",
                )
            )
    return chunks


def split_plain_markdown(
    markdown: str,
    *,
    doc_name: str,
    doc_id: str,
    chunk_size: int = DEFAULT_PDF_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_PDF_CHUNK_OVERLAP,
) -> list[KnowledgeChunk]:
    """Split a directly uploaded non-paginated Markdown document by heading sections."""
    _validate_chunk_params(doc_name, doc_id, chunk_size, chunk_overlap)
    normalized = _normalize_markdown(markdown)
    sections = _extract_heading_sections(normalized, doc_name)

    chunks: list[KnowledgeChunk] = []
    for section_index, (heading_path, section_offset, section_text) in enumerate(sections):
        if not section_text:
            continue
        for rel_start, piece in _recursive_split_with_offsets(
            section_text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=DEFAULT_SEPARATORS,
        ):
            char_start = section_offset + rel_start
            chunk_id = _build_chunk_id(doc_id, section_index, None, char_start, piece)
            chunks.append(
                KnowledgeChunk(
                    chunk_id=chunk_id,
                    doc_id=doc_id,
                    doc_name=doc_name,
                    page=None,
                    char_start=char_start,
                    char_end=char_start + len(piece),
                    text=piece,
                    heading_path=heading_path,
                    review_status="reviewed_markdown",
                )
            )
    return chunks


def split_markdown_for_knowledge(
    markdown: str,
    *,
    doc_name: str,
    doc_id: str,
    is_pdf: bool,
    pdf_pages: int | None = None,
    chunk_size: int = DEFAULT_PDF_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_PDF_CHUNK_OVERLAP,
) -> list[KnowledgeChunk]:
    """Dispatch between page-aware PDF splitting and plain Markdown heading splitting."""
    if is_pdf or has_marker_pagination(markdown):
        return split_paginated_markdown(
            markdown,
            doc_name=doc_name,
            doc_id=doc_id,
            pdf_pages=pdf_pages,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    return split_plain_markdown(
        markdown,
        doc_name=doc_name,
        doc_id=doc_id,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )


def _normalize_markdown(markdown: str) -> str:
    return markdown.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _validate_chunk_params(doc_name: str, doc_id: str, chunk_size: int, chunk_overlap: int) -> None:
    if not doc_name.strip():
        raise ValueError("doc_name must not be empty")
    if not doc_id.strip():
        raise ValueError("doc_id must not be empty")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size")


def _build_chunk_id(
    doc_id: str,
    section_index: int,
    page: int | None,
    char_start: int,
    text: str,
) -> str:
    payload = json.dumps([doc_id, section_index, page, char_start, text], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _extract_heading_sections(
    normalized: str,
    doc_name: str,
) -> list[tuple[tuple[str, ...], int, str]]:
    sections: list[tuple[tuple[str, ...], int, str]] = []
    stack: list[tuple[int, str, int, int]] = []
    fence: str | None = None
    offset = 0
    preamble_end: int | None = None

    for line in normalized.splitlines(keepends=True):
        content = line.rstrip("\n")
        fence_match = _FENCE_RE.match(content)
        if fence_match is not None:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence:
                fence = None
            offset += len(line)
            continue

        if fence is not None:
            offset += len(line)
            continue

        heading_match = _HEADING_RE.match(content)
        if heading_match is None:
            offset += len(line)
            continue

        level = len(heading_match.group(1))
        title = heading_match.group(2).strip()

        if not stack and preamble_end is None:
            preamble_end = offset
            preamble_raw = normalized[:preamble_end]
            preamble_stripped = preamble_raw.strip()
            if preamble_stripped:
                lead = len(preamble_raw) - len(preamble_raw.lstrip())
                sections.append(((doc_name,), lead, preamble_stripped))
        elif stack:
            _flush_heading(stack, normalized, offset, sections, next_level=level)

        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title, offset, offset + len(line)))
        offset += len(line)

    if stack:
        _flush_heading(stack, normalized, len(normalized), sections, next_level=None)
    elif preamble_end is None:
        stripped = normalized.strip()
        if stripped:
            lead = len(normalized) - len(normalized.lstrip())
            sections.append(((doc_name,), lead, stripped))

    return sections


def _flush_heading(
    stack: list[tuple[int, str, int, int]],
    source: str,
    body_end: int,
    sections: list[tuple[tuple[str, ...], int, str]],
    *,
    next_level: int | None,
) -> None:
    level, title, heading_start, body_start = stack[-1]
    raw = source[body_start:body_end]
    stripped = raw.strip()
    heading_path = tuple(item[1] for item in stack)
    if stripped:
        lead = len(raw) - len(raw.lstrip())
        sections.append((heading_path, body_start + lead, stripped))
        return
    # Preserve bodyless leaf headings (outline-style definitions written on the
    # heading line itself), while skipping container headings that precede child
    # subheadings.
    if title and (next_level is None or next_level <= level):
        sections.append((heading_path, heading_start, title))


def _recursive_split_with_offsets(
    text: str,
    *,
    chunk_size: int,
    chunk_overlap: int,
    separators: tuple[str, ...],
) -> list[tuple[int, str]]:
    """Split text recursively using preferred separators and return (start_offset, piece) pairs."""
    if not text.strip():
        return []
    if len(text) <= chunk_size:
        lead = len(text) - len(text.lstrip())
        return [(lead, text.strip())]

    raw_pieces = _split_recursive(text, chunk_size, chunk_overlap, separators)
    results: list[tuple[int, str]] = []
    search_cursor = 0
    for piece in raw_pieces:
        cleaned = piece.strip()
        if not cleaned:
            continue
        found = text.find(cleaned, search_cursor)
        if found == -1:
            found = text.find(cleaned)
        if found == -1:
            found = search_cursor
        results.append((found, cleaned))
        search_cursor = max(search_cursor, found + max(1, len(cleaned) - chunk_overlap))
    return results


def _split_recursive(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
    separators: tuple[str, ...],
) -> list[str]:
    if len(text) <= chunk_size:
        return [text]

    separator = ""
    next_separators: tuple[str, ...] = ()
    for idx, candidate in enumerate(separators):
        if candidate == "":
            separator = ""
            next_separators = ()
            break
        if candidate in text:
            separator = candidate
            next_separators = separators[idx + 1 :]
            break

    if separator == "":
        step = chunk_size - chunk_overlap
        return [text[i : i + chunk_size] for i in range(0, len(text), step)]

    parts = text.split(separator)
    merged: list[str] = []
    current = ""

    for part in parts:
        candidate = f"{current}{separator}{part}" if current else part
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        if current:
            merged.append(current)
            tail = current[-chunk_overlap:] if chunk_overlap > 0 else ""
            current = f"{tail}{separator}{part}" if tail else part
            if len(current) > chunk_size:
                merged.extend(_split_recursive(current, chunk_size, chunk_overlap, next_separators))
                current = ""
        else:
            merged.extend(_split_recursive(part, chunk_size, chunk_overlap, next_separators))
            current = ""

    if current:
        merged.append(current)
    return merged
