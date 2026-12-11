import json
from pathlib import Path

from scripts.teaching_build_chunks import build_chunks
from scripts.teaching_build_index import build_index


class _FixedEmbeddings:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        del text
        return [1.0, 0.0]


def test_build_chunks_and_index_from_markdown(tmp_path: Path) -> None:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "lesson.md").write_text(
        "# 课程\n\n## 第一节\n\n> 来源视频：1（videoId `video-1`）\n\n" + ("内容" * 500),
        encoding="utf-8",
    )
    chunks_path = tmp_path / "chunks.jsonl"
    index_path = tmp_path / "index.json"

    chunk_count = build_chunks(docs_dir, chunks_path)
    index_count = build_index(chunks_path, index_path, _FixedEmbeddings())

    assert chunk_count == 2
    assert index_count == 2
    chunk_rows = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines()]
    assert chunk_rows[0]["docName"] == "lesson.md"
    assert chunk_rows[1]["videoId"] == "video-1"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    assert len(index["items"]) == 2
