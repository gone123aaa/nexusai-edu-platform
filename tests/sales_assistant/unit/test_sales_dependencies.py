"""Regression tests for FR-034 runtime config hot-reload in sales_assistant."""

from __future__ import annotations

from contexts.sales_assistant.interface.dependencies import get_sales_chat_service
from shared.infrastructure.config import get_settings
from shared.infrastructure.llm.deepseek import DeepSeekAdapter
from shared.infrastructure.llm.fake import FakeLLMAdapter


def test_sales_chat_service_reloads_llm_and_threshold_after_settings_cache_clear(
    monkeypatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "fake")
    monkeypatch.setenv("SALES_FAQ_SCORE_THRESHOLD", "0.5")
    get_settings.cache_clear()
    try:
        first = get_sales_chat_service()
        assert isinstance(first._classifier._llm, FakeLLMAdapter)
        assert first._faq_score_threshold == 0.5

        monkeypatch.setenv("LLM_PROVIDER", "deepseek")
        monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-hot-reload")
        monkeypatch.setenv("SALES_FAQ_SCORE_THRESHOLD", "0.72")
        get_settings.cache_clear()

        second = get_sales_chat_service()
        assert isinstance(second._classifier._llm, DeepSeekAdapter)
        assert isinstance(second._replier._llm, DeepSeekAdapter)
        assert second._faq_score_threshold == 0.72
    finally:
        get_settings.cache_clear()
