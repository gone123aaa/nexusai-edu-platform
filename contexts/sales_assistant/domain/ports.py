"""Ports (Protocols) owned by the sales assistant context.

The application layer depends only on these abstractions; concrete adapters live
in `infrastructure/` and are wired in `interface/dependencies.py` (AGENTS.md §6).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol

from contexts.sales_assistant.domain.models import (
    ChatFacts,
    ConversationState,
    CourseCard,
    FaqHit,
    IntentDecision,
    LeadDraft,
    StoredLead,
    SubjectSelection,
    SubjectTree,
)


class IntentClassifierPort(Protocol):
    def classify(self, message: str, state: ConversationState) -> IntentDecision: ...


class SubjectTreePort(Protocol):
    def load(self) -> SubjectTree: ...


class CourseCatalogPort(Protocol):
    def list_courses(self, selection: SubjectSelection) -> list[CourseCard]: ...


class FaqRetrieverPort(Protocol):
    def search(self, query: str, *, top_k: int = 3) -> list[FaqHit]: ...


class ReplyGeneratorPort(Protocol):
    def stream_reply(self, facts: ChatFacts) -> Iterator[str]: ...


class LeadRepository(Protocol):
    def upsert(self, draft: LeadDraft, *, conversation_id: str) -> StoredLead: ...

    def find_by_conversation(self, conversation_id: str) -> list[StoredLead]: ...


class VipReportPort(Protocol):
    def report(self, lead: StoredLead) -> bool: ...


class ConversationLogRepository(Protocol):
    def append_turn(
        self,
        *,
        conversation_id: str,
        user_message: str,
        assistant_message: str,
        sources: list[dict[str, object]],
        meta: dict[str, object] | None,
    ) -> str: ...


class ConversationStatePort(Protocol):
    def load(self, conversation_id: str) -> ConversationState: ...

    def save(self, state: ConversationState) -> None: ...
