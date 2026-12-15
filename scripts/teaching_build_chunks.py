"""Build teaching Markdown chunks into a local JSONL artifact."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.teaching_assistant.domain.rules import extract_video_id  # noqa: E402
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.knowledge.chunking import (  # noqa: E402
    DEFAULT_PDF_CHUNK_OVERLAP,
    DEFAULT_PDF_CHUNK_SIZE,
    KnowledgeChunk,
    split_markdown_for_knowledge,
)

DEFAULT_INPUT_DIR = REPO_ROOT / "data" / "docs"
DEFAULT_OUTPUT_PATH = REPO_ROOT / "storage" / "teaching" / "chunks.jsonl"


def build_chunks(
    input_dir: Path,
    output_path: Path,
    *,
    chunk_size: int = DEFAULT_PDF_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_PDF_CHUNK_OVERLAP,
) -> int:
    """Rebuild chunks.jsonl with the same chunker used by managed imports."""

    rows: list[dict] = []
    for markdown_path in sorted(input_dir.glob("*.md")):
        doc_name = markdown_path.name
        raw_markdown = markdown_path.read_bytes()
        doc_id = hashlib.sha256(raw_markdown).hexdigest()
        chunks = split_markdown_for_knowledge(
            raw_markdown.decode("utf-8-sig"),
            doc_name=doc_name,
            doc_id=doc_id,
            is_pdf=False,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        explicit_video_ids: dict[tuple[str, ...], str] = {}
        for chunk in chunks:
            explicit_video_id = extract_video_id(chunk.text)
            if explicit_video_id is not None:
                explicit_video_ids[chunk.heading_path] = explicit_video_id
            video_id = next(
                (
                    explicit_video_ids[chunk.heading_path[:length]]
                    for length in range(len(chunk.heading_path), 0, -1)
                    if chunk.heading_path[:length] in explicit_video_ids
                ),
                None,
            )
            rows.append(_chunk_to_mapping(chunk, video_id))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary_path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary_path.replace(output_path)
    return len(rows)


def _chunk_to_mapping(chunk: KnowledgeChunk, video_id: str | None) -> dict:
    return {
        "chunkId": chunk.chunk_id,
        "docId": chunk.doc_id,
        "docName": chunk.doc_name,
        "headingPath": list(chunk.heading_path),
        "videoId": video_id,
        "page": chunk.page,
        "text": chunk.text,
        "charStart": chunk.char_start,
        "charEnd": chunk.char_end,
    }


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Build teaching Markdown chunks.")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=settings.pdf_chunk_size or DEFAULT_PDF_CHUNK_SIZE,
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=(
            settings.pdf_chunk_overlap
            if settings.pdf_chunk_overlap is not None
            else DEFAULT_PDF_CHUNK_OVERLAP
        ),
    )
    args = parser.parse_args()

    count = build_chunks(
        args.input_dir,
        args.output,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
    )
    print(f"Built {count} teaching chunks at {args.output}")


if __name__ == "__main__":
    main()
