"""Shared local PDF/Markdown knowledge ingestion, chunking, and atomic vector indexing."""

from shared.infrastructure.knowledge.chunking import (
    DEFAULT_PDF_CHUNK_OVERLAP,
    DEFAULT_PDF_CHUNK_SIZE,
    KnowledgeChunk,
    has_marker_pagination,
    markdown_pages,
    split_markdown_for_knowledge,
    split_paginated_markdown,
    split_plain_markdown,
)
from shared.infrastructure.knowledge.index_publisher import (
    KnowledgeIndexPublisher,
    KnowledgeTarget,
    PublishResult,
    RemoveResult,
    resolve_index_path,
)
from shared.infrastructure.knowledge.pdf_converter import (
    convert_pdf,
    count_pdf_pages,
    render_pdf_page,
    resolve_marker_command,
    write_atomic,
)

__all__ = [
    "DEFAULT_PDF_CHUNK_OVERLAP",
    "DEFAULT_PDF_CHUNK_SIZE",
    "KnowledgeChunk",
    "KnowledgeIndexPublisher",
    "KnowledgeTarget",
    "PublishResult",
    "RemoveResult",
    "convert_pdf",
    "count_pdf_pages",
    "has_marker_pagination",
    "markdown_pages",
    "render_pdf_page",
    "resolve_index_path",
    "resolve_marker_command",
    "split_markdown_for_knowledge",
    "split_paginated_markdown",
    "split_plain_markdown",
    "write_atomic",
]
