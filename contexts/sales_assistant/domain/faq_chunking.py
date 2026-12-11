"""Markdown FAQ chunking for the marketing knowledge base (D-28).

Pure function: no I/O, no framework imports. Used by the offline indexing
script and by data-validation tests.
"""

from __future__ import annotations

import hashlib
import re

from contexts.sales_assistant.domain.models import FaqChunk

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FAQ_ID_RE = re.compile(r"<!--\s*faq-id:\s*([A-Za-z0-9_-]+)\s*-->")
_BLANK_LINES_RE = re.compile(r"\n{3,}")


def chunk_faq(markdown: str) -> tuple[FaqChunk, ...]:
    """Split a FAQ markdown document into one chunk per `###` question.

    `##` headings build the section path; `<!-- faq-id: ... -->` provides a
    stable id, otherwise a short content hash is used. Duplicate ids or empty
    bodies raise ValueError so authoring mistakes fail loudly.
    """
    text = (markdown or "").replace("\r\n", "\n").replace("\r", "\n")
    chunks: list[FaqChunk] = []
    seen_ids: set[str] = set()
    section = ""
    title: str | None = None
    explicit_id: str | None = None
    body: list[str] = []

    def flush() -> None:
        nonlocal title, explicit_id, body
        if title is None:
            return
        cleaned = _BLANK_LINES_RE.sub("\n\n", _FAQ_ID_RE.sub("", "\n".join(body))).strip()
        if not cleaned:
            raise ValueError(f"FAQ 条目缺少内容: {title}")
        faq_id = explicit_id or _fallback_id(section, title)
        if faq_id in seen_ids:
            raise ValueError(f"FAQ id 重复: {faq_id}")
        seen_ids.add(faq_id)
        heading_path = (section, title) if section else (title,)
        chunks.append(FaqChunk(faq_id=faq_id, title=title, heading_path=heading_path, text=cleaned))
        title = None
        explicit_id = None
        body = []

    for line in text.split("\n"):
        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            heading_text = heading.group(2).strip()
            if level == 1:
                flush()
                section = ""
            elif level == 2:
                flush()
                section = heading_text
            elif level == 3:
                flush()
                title = heading_text
            elif title is not None:
                # Deeper headings belong to the current question body.
                body.append(line)
            continue

        if title is None:
            continue
        id_match = _FAQ_ID_RE.search(line)
        if id_match and explicit_id is None:
            explicit_id = id_match.group(1)
        body.append(line)

    flush()
    return tuple(chunks)


def _fallback_id(section: str, title: str) -> str:
    digest = hashlib.sha1(f"{section}\n{title}".encode()).hexdigest()
    return f"faq-{digest[:8]}"
