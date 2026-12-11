from contexts.sales_assistant.domain.models import ConversationState
from contexts.sales_assistant.infrastructure.state import MemoryConversationStateStore
from shared.infrastructure.memory.in_memory import InMemoryStore


def test_state_roundtrip_and_conversation_isolation() -> None:
    store = MemoryConversationStateStore(InMemoryStore())

    store.save(ConversationState("c1", parent_id="1", child_id="11"))

    assert store.load("c1").parent_id == "1"
    assert store.load("c1").child_id == "11"
    assert store.load("c2").parent_id is None


def test_state_expires_after_ttl() -> None:
    now = [1000.0]
    store = MemoryConversationStateStore(
        InMemoryStore(clock=lambda: now[0]),
        ttl_seconds=60,
    )
    store.save(ConversationState("c1", parent_id="1"))

    now[0] += 61

    assert store.load("c1").parent_id is None
