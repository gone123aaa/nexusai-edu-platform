import pytest

from shared.common.exception.base import BadRequestError, LLMUnavailableError
from shared.infrastructure.config import Settings
from shared.infrastructure.llm.deepseek import DeepSeekAdapter
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.fake import FakeLLMAdapter
from shared.infrastructure.memory.in_memory import InMemoryStore


def test_fake_llm_chat_stream_and_call_recording() -> None:
    llm = FakeLLMAdapter(responses=["第一条", "AB"])
    r1 = llm.chat([{"role": "user", "content": "hi"}])
    assert r1.content == "第一条"
    assert r1.prompt_tokens == 2
    assert r1.completion_tokens == 3

    chunks = list(llm.stream([{"role": "user", "content": "stream"}]))
    assert chunks == ["A", "B"]
    assert len(llm.calls) == 2


def test_fake_llm_raises_unavailable_on_configured_error() -> None:
    llm = FakeLLMAdapter(error=RuntimeError("boom"))
    with pytest.raises(LLMUnavailableError):
        llm.chat([{"role": "user", "content": "hi"}])


def test_get_llm_factory_dispatch() -> None:
    fake_settings = Settings(_env_file=None, llm_provider="fake")
    assert isinstance(get_llm(fake_settings), FakeLLMAdapter)

    ds_settings = Settings(_env_file=None, llm_provider="deepseek", deepseek_api_key="sk-test")
    assert isinstance(get_llm(ds_settings), DeepSeekAdapter)

    missing_key = Settings(_env_file=None, llm_provider="deepseek", deepseek_api_key="")
    with pytest.raises(LLMUnavailableError):
        get_llm(missing_key)

    bad_provider = Settings(_env_file=None, llm_provider="unknown")
    with pytest.raises(BadRequestError):
        get_llm(bad_provider)


def test_in_memory_store_ttl_and_delete() -> None:
    now = [100.0]
    store = InMemoryStore(clock=lambda: now[0])

    store.set("k1", {"step": 1}, ttl_seconds=10)
    assert store.get("k1") == {"step": 1}

    now[0] = 109.9
    assert store.get("k1") == {"step": 1}

    now[0] = 110.0
    assert store.get("k1") is None

    store.set("k2", "persist")
    assert store.get("k2") == "persist"
    store.delete("k2")
    assert store.get("k2") is None
