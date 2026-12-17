import json

from contexts.sales_assistant.domain import rules
from contexts.sales_assistant.domain.models import (
    ChatTurn,
    ConversationState,
    CourseCard,
    Intent,
)
from contexts.sales_assistant.infrastructure.state import MemoryConversationStateStore
from shared.infrastructure.memory.in_memory import InMemoryStore


def _long_text(size: int) -> str:
    return "问" * size


def test_turn_window_keeps_last_six_rounds() -> None:
    state = ConversationState("c1")
    for index in range(7):
        state = rules.append_turn(state, "user", f"u{index}")
        state = rules.append_turn(state, "assistant", f"a{index}")

    assert len(state.recent_turns) == rules.MAX_TURNS
    assert state.recent_turns[0] == ChatTurn("user", "u1")
    assert state.recent_user_messages == ("u1", "u2", "u3", "u4", "u5", "u6")


def test_single_turn_is_truncated_to_500_chars() -> None:
    state = rules.append_turn(ConversationState("c1"), "user", _long_text(600))

    turn = state.recent_turns[0]
    assert len(turn.text) == rules.MAX_TURN_CHARS
    assert turn.text.endswith("…")


def test_total_history_is_limited_to_2000_chars() -> None:
    state = ConversationState("c1")
    for index in range(5):
        state = rules.append_turn(state, "user", f"{index}" + _long_text(499))

    assert sum(len(turn.text) for turn in state.recent_turns) <= rules.MAX_HISTORY_CHARS


def test_remember_courses_dedupes_caps_and_truncates() -> None:
    courses = [CourseCard(f"c{index}", f"课程{index}", 60, _long_text(200)) for index in range(6)]
    state = rules.remember_courses(ConversationState("c1"), courses)
    state = rules.remember_courses(state, courses)

    assert [course.course_id for course in state.last_courses] == [
        "c0",
        "c1",
        "c2",
        "c3",
        "c4",
    ]
    assert len(state.last_courses[0].description) <= rules.MAX_COURSE_DESCRIPTION


def test_state_store_roundtrip_is_json_serializable() -> None:
    memory = InMemoryStore()
    store = MemoryConversationStateStore(memory)
    state = ConversationState(
        "c1",
        parent_id="1",
        child_id="11",
        last_intent=Intent.COURSE_INTRO,
        recent_turns=(ChatTurn("user", "有哪些课"), ChatTurn("assistant", "推荐这门课")),
        recent_user_messages=("有哪些课",),
        last_courses=(CourseCard("c1", "示例课程", 60, "简介"),),
        lead_captured=True,
    )

    store.save(state)

    raw = memory.get("sales_assistant:state:c1")
    assert isinstance(raw, dict)
    json.dumps(raw, ensure_ascii=False)
    assert raw["leadCaptured"] is True
    loaded = store.load("c1")
    assert loaded.parent_id == "1"
    assert loaded.child_id == "11"
    assert loaded.last_intent is Intent.COURSE_INTRO
    assert loaded.recent_turns == state.recent_turns
    assert loaded.last_courses == state.last_courses
    assert loaded.lead_captured is True


def test_state_store_decodes_legacy_payload_without_lead_captured() -> None:
    memory = InMemoryStore()
    memory.set(
        "sales_assistant:state:legacy",
        {"conversationId": "legacy", "parentId": "1", "childId": None},
        ttl_seconds=60,
    )
    store = MemoryConversationStateStore(memory)

    loaded = store.load("legacy")

    assert loaded.parent_id == "1"
    assert loaded.lead_captured is False
