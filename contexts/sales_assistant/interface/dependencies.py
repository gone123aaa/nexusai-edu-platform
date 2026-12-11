"""Composition root for the sales assistant context (D-23)."""

from __future__ import annotations

from functools import lru_cache

from contexts.sales_assistant.application.services import SubjectTreeService
from contexts.sales_assistant.infrastructure.subject_tree import JsonSubjectTreeLoader


@lru_cache(maxsize=1)
def get_subject_tree_port() -> JsonSubjectTreeLoader:
    """Process-wide loader so the seed file is read once, lazily (AGENTS.md §8)."""
    return JsonSubjectTreeLoader()


def get_subject_tree_service() -> SubjectTreeService:
    return SubjectTreeService(get_subject_tree_port())
