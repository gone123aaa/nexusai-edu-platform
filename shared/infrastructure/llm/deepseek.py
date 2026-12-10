from collections.abc import Iterator
from typing import Any

from langchain_openai import ChatOpenAI

from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.llm.port import LLMResult


class DeepSeekAdapter:
    """DeepSeek LLM adapter backed by langchain-openai ChatOpenAI."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: int = 60,
    ) -> None:
        if not api_key:
            raise LLMUnavailableError("未配置 DEEPSEEK_API_KEY")
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
        self._timeout_seconds = timeout_seconds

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
