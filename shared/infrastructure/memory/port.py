from typing import Any, Protocol


class MemoryPort(Protocol):
    """Short-lived key-value store with optional TTL in seconds."""

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None: ...

    def get(self, key: str) -> Any | None: ...

    def delete(self, key: str) -> None: ...


class LockPort(Protocol):
    """Short-lived atomic distributed lock (D-34: in_memory or Redis SET NX EX)."""

    def acquire_lock(self, key: str, token: str, ttl_seconds: int) -> bool: ...

    def release_lock(self, key: str, token: str) -> None: ...
