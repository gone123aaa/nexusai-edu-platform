from typing import Any, Protocol


class MemoryPort(Protocol):
    """Short-lived key-value store with optional TTL in seconds."""

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None: ...

    def get(self, key: str) -> Any | None: ...

    def delete(self, key: str) -> None: ...
