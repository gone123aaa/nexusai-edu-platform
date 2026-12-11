"""千问 flash 本地适配器的离线测试（不触网、不发起真实 LLM 调用）。"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNNERS = REPO_ROOT / "eval" / "runners"


def _load_runner(name: str):
    spec = importlib.util.spec_from_file_location(name, RUNNERS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


QG = _load_runner("self_practice_question_eval")
GR = _load_runner("self_practice_grading_eval")

from contexts.self_practice.infrastructure.qwen_llm import (  # noqa: E402
    ALI_KEY_ENV,
    QWEN_BASE_URL,
    QWEN_MODEL,
    QwenLLMAdapter,
    ali_key_from_env,
    build_qwen_llm,
)
from shared.common.exception.base import LLMUnavailableError  # noqa: E402


class TestQwenAdapter:
    def test_constants(self) -> None:
        assert ALI_KEY_ENV == "ALI_KEY"
        assert QWEN_MODEL == "qwen-flash"
        assert QWEN_BASE_URL == "https://dashscope.aliyuncs.com/compatible-mode/v1"

    def test_empty_key_rejected(self) -> None:
        with pytest.raises(LLMUnavailableError, match="ALI_KEY"):
            QwenLLMAdapter(api_key="")

    def test_ali_key_from_env(self) -> None:
        with patch.dict(os.environ, {"ALI_KEY": "  sk-test-key  "}):
            assert ali_key_from_env() == "sk-test-key"
        with patch.dict(os.environ, {"ALI_KEY": ""}):
            assert ali_key_from_env() == ""

    def test_build_qwen_llm_uses_env(self) -> None:
        with patch.dict(os.environ, {"ALI_KEY": "sk-test-key"}):
            llm = build_qwen_llm(timeout_seconds=7)
        assert isinstance(llm, QwenLLMAdapter)
        assert llm.model == QWEN_MODEL
        assert llm._timeout_seconds == 7

    def test_build_qwen_llm_without_key_raises(self) -> None:
        with patch.dict(os.environ, {"ALI_KEY": ""}):
            with pytest.raises(LLMUnavailableError, match="ALI_KEY"):
                build_qwen_llm()


class TestResolveLLM:
    """两个 runner 的 provider 选择逻辑：ALI_KEY 优先，deepseek/fake 回退。"""

    def _settings(self, *, provider: str = "fake", key: str = "") -> SimpleNamespace:
        return SimpleNamespace(
            llm_provider=provider,
            deepseek_api_key=key,
            deepseek_base_url="https://api.deepseek.com/v1",
            deepseek_model="deepseek-chat",
            llm_timeout_seconds=60,
        )

    @pytest.mark.parametrize("runner", [QG, GR])
    def test_ali_key_wins(self, runner) -> None:
        with patch.dict(os.environ, {"ALI_KEY": "sk-test-key"}):
            llm, provider, model = runner.resolve_llm(self._settings(provider="fake"), False)
        assert provider == "qwen"
        assert model == QWEN_MODEL
        assert isinstance(llm, QwenLLMAdapter)

    @pytest.mark.parametrize("runner", [QG, GR])
    def test_deepseek_fallback(self, runner) -> None:
        with patch.dict(os.environ, {"ALI_KEY": ""}):
            llm, provider, model = runner.resolve_llm(
                self._settings(provider="deepseek", key="sk-ds"), False
            )
        assert provider == "deepseek"
        assert model == "deepseek-chat"
        assert llm

    @pytest.mark.parametrize("runner", [QG, GR])
    def test_fake_requires_allow_flag(self, runner) -> None:
        with patch.dict(os.environ, {"ALI_KEY": ""}):
            with pytest.raises(SystemExit, match="ALI_KEY"):
                runner.resolve_llm(self._settings(provider="fake"), False)
            llm, provider, model = runner.resolve_llm(self._settings(provider="fake"), True)
        assert provider == "fake"
        assert model == "fake"
        assert llm
