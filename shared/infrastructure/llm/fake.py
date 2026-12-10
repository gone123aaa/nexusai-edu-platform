from collections.abc import Iterator
from typing import Any

from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.llm.port import LLMResult


class FakeLLMAdapter:
    """Deterministic fake LLM for offline tests (records all incoming calls)."""

    def __init__(
        self,
        responses: list[str] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self._responses = list(responses) if responses is not None else ["ok"]
        self._error = error
        self._index = 0
        self.calls: list[list[dict[str, str]]] = []

    def _next_content(self, messages: list[dict[str, str]]) -> str:
        self.calls.append([dict(m) for m in messages])
        if self._error is not None:
            if isinstance(self._error, LLMUnavailableError):
                raise self._error
            raise LLMUnavailableError(str(self._error)) from self._error
        if not self._responses:
            return ""
        content = self._responses[min(self._index, len(self._responses) - 1)]
        self._index += 1
        return content

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResult:
        del temperature, response_format
        content = self._next_content(messages)
        return LLMResult(
            content=content,
            prompt_tokens=sum(len(m.get("content", "")) for m in messages),
            completion_tokens=len(content),
        )

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
    ) -> Iterator[str]:
        del temperature
        content = self._next_content(messages)
        yield from content
