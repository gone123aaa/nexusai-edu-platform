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


@pytest.fixture
def tree() -> SubjectTree:
    return rules.parse_subject_tree(RAW_TREE)
