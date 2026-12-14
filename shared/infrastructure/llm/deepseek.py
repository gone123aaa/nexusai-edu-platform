from collections.abc import Iterator
from typing import Any

from langchain_openai import ChatOpenAI

from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.llm.port import LLMResult
from shared.infrastructure.llm.usage_recorder import UsageRecorder


class DeepSeekAdapter:
    """DeepSeek LLM adapter backed by langchain-openai ChatOpenAI."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: int = 60,
        usage_recorder: UsageRecorder | None = None,
    ) -> None:
        if not api_key:
            raise LLMUnavailableError("未配置 DEEPSEEK_API_KEY")
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._usage_recorder = usage_recorder

    def _build_client(
        self,
        *,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
        stream_usage: bool = False,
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
        if stream_usage:
            kwargs["stream_usage"] = True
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
        if self._usage_recorder is not None:
            self._usage_recorder(self._model, prompt_tokens, completion_tokens)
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
        prompt_tokens = 0
        completion_tokens = 0
        try:
            client = self._build_client(
                temperature=temperature,
                stream_usage=(self._usage_recorder is not None),
            )
            for chunk in client.stream(messages):
                usage = getattr(chunk, "usage_metadata", None) or {}
                if usage:
                    prompt_tokens = int(usage.get("input_tokens", prompt_tokens) or prompt_tokens)
                    completion_tokens = int(
                        usage.get("output_tokens", completion_tokens) or completion_tokens
                    )
                text = chunk.content if isinstance(chunk.content, str) else ""
                if text:
                    yield text
        except Exception as exc:
            raise LLMUnavailableError("大模型流式调用失败，请稍后重试") from exc
        if self._usage_recorder is not None:
            self._usage_recorder(self._model, prompt_tokens, completion_tokens)
