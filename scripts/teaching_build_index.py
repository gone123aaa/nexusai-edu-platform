"""Build the local teaching JSON vector index."""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.teaching_assistant.domain.models import DocumentChunk  # noqa: E402
from contexts.teaching_assistant.infrastructure.json_index import (  # noqa: E402
    build_json_index,
)
from shared.infrastructure.embeddings import EmbeddingsPort, get_embeddings  # noqa: E402

DEFAULT_CHUNKS_PATH = REPO_ROOT / "storage" / "teaching" / "chunks.jsonl"
DEFAULT_INDEX_PATH = REPO_ROOT / "storage" / "teaching" / "vector_index.json"


def build_index(
    chunks_path: Path,
    index_path: Path,
    embeddings: EmbeddingsPort | None = None,
) -> int:
    """Rebuild the local JSON vector index from chunks.jsonl."""

    chunks = _load_chunks(chunks_path)
    build_json_index(chunks, embeddings or get_embeddings(), index_path)
    return len(chunks)


def _load_chunks(chunks_path: Path) -> list[DocumentChunk]:
    chunks = []
    for line in chunks_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        chunks.append(
            DocumentChunk(
                chunk_id=str(item["chunkId"]),
                doc_name=str(item["docName"]),
                heading_path=tuple(str(value) for value in item["headingPath"]),
                video_id=str(item["videoId"]) if item.get("videoId") is not None else None,
                text=str(item["text"]),
                char_start=int(item["charStart"]),
                doc_id=str(item["docId"]) if item.get("docId") is not None else None,
                page=int(item["page"]) if item.get("page") is not None else None,
                char_end=int(item["charEnd"]) if item.get("charEnd") is not None else None,
            )
        )
    return chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the teaching JSON vector index.")
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_INDEX_PATH)
    args = parser.parse_args()

    count = build_index(args.chunks, args.output)
    print(f"Indexed {count} teaching chunks at {args.output}")


if __name__ == "__main__":
    main()
