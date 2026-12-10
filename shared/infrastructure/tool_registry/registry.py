from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    handler: Callable[..., Any]


class ToolRegistry:
    """Registry that isolates registered tools by bounded context name."""

    def __init__(self) -> None:
        self._tools: dict[str, dict[str, ToolDefinition]] = {}

    def register(
        self,
        context: str,
        name: str,
        handler: Callable[..., Any],
        *,
        description: str = "",
    ) -> None:
        bucket = self._tools.setdefault(context, {})
        bucket[name] = ToolDefinition(name=name, description=description, handler=handler)

    def get(self, context: str, name: str) -> ToolDefinition | None:
        return self._tools.get(context, {}).get(name)

    def list_tools(self, context: str) -> list[ToolDefinition]:
        return list(self._tools.get(context, {}).values())
