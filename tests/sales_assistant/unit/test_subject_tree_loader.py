import json

import pytest

from contexts.sales_assistant.infrastructure.subject_tree import JsonSubjectTreeLoader
from shared.common.exception.base import InternalError


def test_loader_reads_tree_and_caches_result(tmp_path) -> None:
    path = tmp_path / "subjects.json"
    path.write_text(
        json.dumps(
            {"subjects": [{"id": "1", "title": "人工智能", "children": []}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    loader = JsonSubjectTreeLoader(path)
    first = loader.load()
    second = loader.load()

    assert first is second
    assert first.roots[0].title == "人工智能"


def test_loader_missing_file_raises_internal_error(tmp_path) -> None:
    loader = JsonSubjectTreeLoader(tmp_path / "missing.json")

    with pytest.raises(InternalError):
        loader.load()


def test_loader_invalid_json_raises_internal_error(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(InternalError):
        JsonSubjectTreeLoader(path).load()


def test_loader_invalid_shape_raises_internal_error(tmp_path) -> None:
    path = tmp_path / "bad-shape.json"
    path.write_text(json.dumps({"subjects": []}), encoding="utf-8")

    with pytest.raises(InternalError):
        JsonSubjectTreeLoader(path).load()
