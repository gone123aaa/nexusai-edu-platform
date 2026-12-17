"""Conversation state adapter backed by the shared memory store.

State is persisted as a JSON-serializable dict so the same adapter works with
the in-memory store today and a Redis-backed ``create_memory_store()`` later
(D-33). TTL stays at 2 hours.
"""

from __future__ import annotations

from typing import Any

from contexts.sales_assistant.domain.models import ChatTurn, ConversationState, CourseCard, Intent
from shared.infrastructure.memory.port import MemoryPort

_STATE_KEY_PREFIX = "sales_assistant:state:"
_TTL_SECONDS = 7200


class MemoryConversationStateStore:
    """Keep multi-turn classification state per conversationId with a TTL."""

    def __init__(self, memory: MemoryPort, *, ttl_seconds: int = _TTL_SECONDS) -> None:
        self._memory = memory
        self._ttl_seconds = ttl_seconds

    def load(self, conversation_id: str) -> ConversationState:
        cached = self._memory.get(self._key(conversation_id))
        if isinstance(cached, ConversationState):
            # Backward compatibility for values written before the JSON codec.
            return cached
        if isinstance(cached, dict):
            return _decode_state(conversation_id, cached)
        return ConversationState(conversation_id=conversation_id)

    def save(self, state: ConversationState) -> None:
        self._memory.set(
            self._key(state.conversation_id),
            _encode_state(state),
            ttl_seconds=self._ttl_seconds,
        )

    @staticmethod
    def _key(conversation_id: str) -> str:
        return f"{_STATE_KEY_PREFIX}{conversation_id}"


def _encode_state(state: ConversationState) -> dict[str, Any]:
    return {
        "conversationId": state.conversation_id,
        "parentId": state.parent_id,
        "childId": state.child_id,
        "lastIntent": state.last_intent.value if state.last_intent is not None else None,
        "recentUserMessages": list(state.recent_user_messages),
        "recentTurns": [{"role": turn.role, "text": turn.text} for turn in state.recent_turns],
        "lastCourses": [
            {
                "courseId": course.course_id,
                "title": course.title,
                "durationMinutes": course.duration_minutes,
                "description": course.description,
                "cover": course.cover,
            }
            for course in state.last_courses
        ],
        "leadCaptured": state.lead_captured,
    }


def _decode_state(conversation_id: str, data: dict[str, Any]) -> ConversationState:
    raw_intent = data.get("lastIntent")
    intent = Intent(raw_intent) if isinstance(raw_intent, str) and raw_intent else None
    turns = tuple(
        ChatTurn(role=str(item["role"]), text=str(item["text"]))
        for item in data.get("recentTurns") or []
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"}
    )
    courses = tuple(
        CourseCard(
            course_id=str(item["courseId"]),
            title=str(item["title"]),
            duration_minutes=int(item.get("durationMinutes") or 0),
            description=str(item.get("description") or ""),
            cover=str(item["cover"]) if item.get("cover") else None,
        )
        for item in data.get("lastCourses") or []
        if isinstance(item, dict) and item.get("courseId") and item.get("title")
    )
    user_messages = tuple(str(text) for text in data.get("recentUserMessages") or ())
    if not user_messages:
        user_messages = tuple(turn.text for turn in turns if turn.role == "user")
    return ConversationState(
        conversation_id=conversation_id,
        parent_id=_optional_str(data.get("parentId")),
        child_id=_optional_str(data.get("childId")),
        last_intent=intent,
        recent_user_messages=user_messages,
        recent_turns=turns,
        last_courses=courses,
        lead_captured=bool(data.get("leadCaptured", False)),
    )


def _optional_str(value: Any) -> str | None:
    return str(value) if value else None
