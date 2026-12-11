"""Application services for the sales assistant context."""

from __future__ import annotations

from contexts.sales_assistant.domain.models import SubjectTree
from contexts.sales_assistant.domain.ports import SubjectTreePort


class SubjectTreeService:
    """Read-only use case: return the single classification tree (D-20)."""

    def __init__(self, tree_port: SubjectTreePort) -> None:
        self._tree_port = tree_port

    def get_tree(self) -> SubjectTree:
        return self._tree_port.load()
