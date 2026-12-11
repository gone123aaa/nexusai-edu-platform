import pytest

from contexts.sales_assistant.domain import rules
from contexts.sales_assistant.domain.models import SubjectTree

RAW_TREE = {
    "version": 1,
    "updatedAt": "2026-12-10",
    "subjects": [
        {
            "id": "1",
            "title": "人工智能",
            "description": "AI 方向",
            "icon": "Cpu",
            "children": [
                {"id": "11", "title": "大模型应用开发岗"},
                {"id": "12", "title": "大模型算法开发岗"},
            ],
        },
        {
            "id": "2",
            "title": "前端开发",
            "children": [{"id": "21", "title": "JavaScript"}],
        },
    ],
}


def test_parse_subject_tree_builds_roots_and_children() -> None:
    tree = rules.parse_subject_tree(RAW_TREE)

    assert isinstance(tree, SubjectTree)
    assert [root.title for root in tree.roots] == ["人工智能", "前端开发"]
    assert tree.roots[0].children[1].title == "大模型算法开发岗"
    assert tree.roots[0].icon == "Cpu"
    assert tree.version == 1
    assert tree.updated_at == "2026-12-10"


def test_parse_subject_tree_allows_optional_fields_and_empty_children() -> None:
    tree = rules.parse_subject_tree({"subjects": [{"id": "1", "title": "A", "children": []}]})

    assert tree.roots[0].description == ""
    assert tree.roots[0].icon == ""
    assert tree.roots[0].children == ()
    assert tree.version == 0
    assert tree.updated_at == ""


@pytest.mark.parametrize(
    "raw",
    [
        {},
        {"subjects": []},
        {"subjects": "not-a-list"},
        {"subjects": [{"title": "A", "children": []}]},
        {"subjects": [{"id": "", "title": "A", "children": []}]},
        {"subjects": [{"id": "1", "title": "", "children": []}]},
        {"subjects": [{"id": "1", "title": "A"}]},
        {"subjects": [{"id": 1, "title": "A", "children": []}]},
        {"subjects": [{"id": "1", "title": "A", "children": "not-a-list"}]},
        {"subjects": [{"id": "1", "title": "A", "children": [{"id": "1", "title": "B"}]}]},
        {
            "subjects": [
                {"id": "1", "title": "A", "children": []},
                {"id": "1", "title": "B", "children": []},
            ]
        },
    ],
)
def test_parse_subject_tree_rejects_invalid_payload(raw: object) -> None:
    with pytest.raises(ValueError):
        rules.parse_subject_tree(raw)


def test_find_root_and_child_by_id_or_trimmed_title() -> None:
    tree = rules.parse_subject_tree(RAW_TREE)

    root = rules.find_root(tree, "1")
    assert root is not None
    assert root.title == "人工智能"
    assert rules.find_root(tree, " 前端开发 ").id == "2"
    assert rules.find_root(tree, "不存在的方向") is None

    child = rules.find_child(root, "大模型算法开发岗")
    assert child is not None
    assert child.id == "12"
    assert rules.find_child(root, "JavaScript") is None
    assert rules.find_child(root, "11").title == "大模型应用开发岗"
