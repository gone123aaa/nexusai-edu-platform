"""Build teaching Markdown chunks into a local JSONL artifact."""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.teaching_assistant.domain.models import DocumentChunk  # noqa: E402
from contexts.teaching_assistant.domain.rules import chunk_markdown  # noqa: E402

DEFAULT_INPUT_DIR = REPO_ROOT / "data" / "docs"
DEFAULT_OUTPUT_PATH = REPO_ROOT / "storage" / "teaching" / "chunks.jsonl"


def build_chunks(input_dir: Path, output_path: Path) -> int:
    """Rebuild chunks.jsonl from all Markdown files in input_dir."""

    chunks: list[DocumentChunk] = []
    for markdown_path in sorted(input_dir.glob("*.md")):
        chunks.extend(
            chunk_markdown(
                markdown_path.read_text(encoding="utf-8"),
                markdown_path.name,
            )
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary_path.open("w", encoding="utf-8", newline="\n") as handle:
        for chunk in chunks:
            handle.write(json.dumps(_chunk_to_mapping(chunk), ensure_ascii=False) + "\n")
    temporary_path.replace(output_path)
    return len(chunks)


def _chunk_to_mapping(chunk: DocumentChunk) -> dict:
    return {
        "chunkId": chunk.chunk_id,
        "docName": chunk.doc_name,
        "headingPath": list(chunk.heading_path),
        "videoId": chunk.video_id,
        "text": chunk.text,
        "charStart": chunk.char_start,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build teaching Markdown chunks.")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    count = build_chunks(args.input_dir, args.output)
    print(f"Built {count} teaching chunks at {args.output}")


if __name__ == "__main__":
    main()
