from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMResult:
    content: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LLMPort(Protocol):
    """Unified LLM protocol implemented by DeepSeekAdapter and FakeLLMAdapter."""

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResult: ...

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
    ) -> Iterator[str]: ...
