import time
from collections.abc import Callable
from threading import Lock
from typing import Any


class InMemoryStore:
    """Thread-safe in-process KV store with monotonic-clock TTL expiration."""

    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        self._clock = clock if clock is not None else time.monotonic
        self._lock = Lock()
        self._data: dict[str, tuple[Any, float | None]] = {}

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        expires_at = (
            self._clock() + ttl_seconds if ttl_seconds is not None and ttl_seconds > 0 else None
        )
        with self._lock:
            self._data[key] = (value, expires_at)

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if expires_at is not None and self._clock() >= expires_at:
                del self._data[key]
                return None
            return value

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)
