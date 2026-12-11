"""Build the marketing FAQ local vector index (D-18).

Usage:
    .venv\\Scripts\\python.exe scripts/sales_build_faq_index.py
    .venv\\Scripts\\python.exe scripts/sales_build_faq_index.py \\
        --source data/faq/faq.md --out storage/sales_faq_index.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.sales_assistant.domain.faq_chunking import chunk_faq  # noqa: E402
from contexts.sales_assistant.infrastructure.faq_index import build_faq_index  # noqa: E402
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.embeddings import get_embeddings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the marketing FAQ vector index.")
    parser.add_argument(
        "--source",
        default=str(REPO_ROOT / "data" / "faq" / "faq.md"),
        help="FAQ Markdown file (default: data/faq/faq.md)",
    )
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "storage" / "sales_faq_index.json"),
        help="Output JSON index (default: storage/sales_faq_index.json)",
    )
    args = parser.parse_args()

    chunks = chunk_faq(Path(args.source).read_text(encoding="utf-8"))
    index = build_faq_index(chunks, get_embeddings(get_settings()))

    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Built FAQ index with {len(chunks)} chunks -> {output}")


if __name__ == "__main__":
    main()
