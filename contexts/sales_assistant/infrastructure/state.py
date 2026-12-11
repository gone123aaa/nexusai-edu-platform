"""Conversation state adapter backed by the shared in-process memory store."""

from __future__ import annotations

from contexts.sales_assistant.domain.models import ConversationState
from shared.infrastructure.memory.port import MemoryPort

_STATE_KEY_PREFIX = "sales_assistant:state:"


class MemoryConversationStateStore:
    """Keep multi-turn classification state per conversationId with a TTL."""

    def __init__(self, memory: MemoryPort, *, ttl_seconds: int = 7200) -> None:
        self._memory = memory
        self._ttl_seconds = ttl_seconds

    def load(self, conversation_id: str) -> ConversationState:
        cached = self._memory.get(self._key(conversation_id))
        if isinstance(cached, ConversationState):
            return cached
        return ConversationState(conversation_id=conversation_id)

    def save(self, state: ConversationState) -> None:
        self._memory.set(
            self._key(state.conversation_id),
            state,
            ttl_seconds=self._ttl_seconds,
        )

    @staticmethod
    def _key(conversation_id: str) -> str:
        return f"{_STATE_KEY_PREFIX}{conversation_id}"
