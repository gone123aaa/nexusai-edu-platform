"""千问 Flash 的本地联调适配器（不改动 shared）。

背景：开发者指定真实联调改用千问 flash，key 从系统环境变量 ``ALI_KEY`` 读取。
LLM 的公共装配（config / factory / deepseek adapter）属于组长维护的 ``shared/``，
按 AGENTS.md §4.2 不能直接修改，故本模块在 ``self_practice.infrastructure`` 内
提供一个与 ``LLMPort`` 兼容的本地适配器，供本模块装配点（D-23）与评估脚本使用。

设计取舍：
- 千问 OpenAI 兼容模式：``https://dashscope.aliyuncs.com/compatible-mode/v1``，
  模型 ``qwen-flash``；通过 ``langchain_openai`` 复用与 DeepSeekAdapter 相同的
  ``chat`` / ``stream`` 语义与 token 统计，不引入新依赖。
- AGENTS.md §5 要求配置统一走 ``get_settings()``、业务代码不读 ``os.environ``。
  这是对本地联调适配器的有意偏离：读取 ``ALI_KEY`` 的逻辑收敛在
  :func:`ali_key_from_env` 单点，domain / application 层不接触环境变量。
  若后续组长把千问纳入 ``shared`` 装配，本模块可整体删除。
- 自动化测试一律使用 ``FakeLLMAdapter``；本适配器仅用于开发者明确授权后的
  真实联调 / 评估（§9.2）。
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

from langchain_openai import ChatOpenAI

from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.llm.port import LLMResult

ALI_KEY_ENV = "ALI_KEY"
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QWEN_MODEL = "qwen-flash"


def ali_key_from_env() -> str:
    """返回系统环境变量 ALI_KEY；未设置时返回空字符串（不输出密钥）。"""
    return (os.environ.get(ALI_KEY_ENV) or "").strip()


class QwenLLMAdapter:
    """千问 Flash 适配器，经 OpenAI 兼容端点调用，实现 ``LLMPort``。"""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = QWEN_BASE_URL,
        model: str = QWEN_MODEL,
        timeout_seconds: int = 60,
    ) -> None:
        if not api_key:
            raise LLMUnavailableError(f"未配置系统环境变量 {ALI_KEY_ENV}")
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
        self._timeout_seconds = timeout_seconds

    @property
    def model(self) -> str:
        return self._model

    def _build_client(
        self,
        *,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatOpenAI:
        kwargs: dict[str, Any] = {
            "api_key": self._api_key,
            "base_url": self._base_url,
            "model": self._model,
            "timeout": self._timeout_seconds,
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if response_format is not None:
            kwargs["model_kwargs"] = {"response_format": response_format}
        return ChatOpenAI(**kwargs)

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResult:
        try:
            client = self._build_client(
                temperature=temperature,
                response_format=response_format,
            )
            response = client.invoke(messages)
        except Exception as exc:
            raise LLMUnavailableError("大模型调用失败，请稍后重试") from exc

        usage = getattr(response, "usage_metadata", None) or {}
        prompt_tokens = int(usage.get("input_tokens", 0) or 0)
        completion_tokens = int(usage.get("output_tokens", 0) or 0)
        content = response.content if isinstance(response.content, str) else str(response.content)
        return LLMResult(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
    ) -> Iterator[str]:
        try:
            client = self._build_client(temperature=temperature)
            for chunk in client.stream(messages):
                text = chunk.content if isinstance(chunk.content, str) else ""
                if text:
                    yield text
        except Exception as exc:
            raise LLMUnavailableError("大模型流式调用失败，请稍后重试") from exc


def build_qwen_llm(*, timeout_seconds: int = 60) -> QwenLLMAdapter:
    """从系统环境变量 ALI_KEY 构造千问 Flash 适配器。"""
    return QwenLLMAdapter(api_key=ali_key_from_env(), timeout_seconds=timeout_seconds)
