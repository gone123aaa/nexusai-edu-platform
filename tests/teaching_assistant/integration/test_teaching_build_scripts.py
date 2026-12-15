import hashlib
import json
from pathlib import Path

from scripts.teaching_build_chunks import build_chunks
from scripts.teaching_build_index import build_index
from shared.infrastructure.knowledge.chunking import (
    DEFAULT_PDF_CHUNK_OVERLAP,
    DEFAULT_PDF_CHUNK_SIZE,
    split_markdown_for_knowledge,
)


class _FixedEmbeddings:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        del text
        return [1.0, 0.0]


def test_build_chunks_and_index_from_markdown(tmp_path: Path) -> None:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    markdown = (
        "# 课程\n\n## 第一节\n\n> 来源视频：1（videoId `video-1`）\n\n"
        + ("内容" * 350)
        + "\n\n### 生态\n\n#### langchain-core: 基础抽象\n\n"
        "#### langchain-community: 第三方集成\n\n## 第二节\n\n正文"
    )
    (docs_dir / "lesson.md").write_text(markdown, encoding="utf-8")
    chunks_path = tmp_path / "chunks.jsonl"
    index_path = tmp_path / "index.json"

    chunk_count = build_chunks(docs_dir, chunks_path)
    index_count = build_index(chunks_path, index_path, _FixedEmbeddings())

    chunk_rows = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines()]
    expected = split_markdown_for_knowledge(
        markdown,
        doc_name="lesson.md",
        doc_id=chunk_rows[0]["docId"],
        is_pdf=False,
        chunk_size=DEFAULT_PDF_CHUNK_SIZE,
        chunk_overlap=DEFAULT_PDF_CHUNK_OVERLAP,
    )

    assert chunk_count == len(expected)
    assert index_count == len(expected)
    assert [row["chunkId"] for row in chunk_rows] == [chunk.chunk_id for chunk in expected]
    assert [row["text"] for row in chunk_rows] == [chunk.text for chunk in expected]
    assert [row["headingPath"] for row in chunk_rows] == [
        list(chunk.heading_path) for chunk in expected
    ]
    assert all(
        row["docId"] == hashlib.sha256((docs_dir / "lesson.md").read_bytes()).hexdigest()
        for row in chunk_rows
    )
    assert all(row["charEnd"] >= row["charStart"] for row in chunk_rows)
    assert any(row["headingPath"][-1] == "langchain-core: 基础抽象" for row in chunk_rows)
    assert all(row["headingPath"] != ["课程", "第一节", "生态"] for row in chunk_rows)
    assert chunk_rows[0]["docName"] == "lesson.md"
    assert chunk_rows[0]["videoId"] == "video-1"

    index = json.loads(index_path.read_text(encoding="utf-8"))
    assert len(index["items"]) == len(expected)
    assert all(item["docId"] for item in index["items"])
    assert all("charEnd" in item for item in index["items"])
