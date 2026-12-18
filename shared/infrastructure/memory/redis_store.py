"""Redis-backed MemoryPort adapter and factory (D-34).

Uses safe JSON serialization and lazy-imports `redis` only when `memory_backend == "redis"`
so local dev and tests remain dependency-free when using `InMemoryStore`.
"""

from __future__ import annotations

import json
from typing import Any, Protocol

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.memory.in_memory import InMemoryStore
from shared.infrastructure.memory.port import MemoryPort

_RELEASE_LOCK_LUA = (
    "if redis.call('get', KEYS[1]) == ARGV[1] then "
    "return redis.call('del', KEYS[1]) "
    "else return 0 end"
)


class _RedisLike(Protocol):
    def set(self, name: str, value: str, ex: int | None = None, nx: bool = False) -> Any: ...

    def get(self, name: str) -> str | bytes | None: ...

    def delete(self, *names: str) -> Any: ...


class RedisMemoryStore:
    """MemoryPort implementation backed by Redis with JSON serialization."""

    def __init__(self, client: _RedisLike, *, key_prefix: str = "mbz:") -> None:
        self._client = client
        self._key_prefix = key_prefix

    @classmethod
    def from_url(cls, redis_url: str, *, key_prefix: str = "mbz:") -> RedisMemoryStore:
        try:
            import redis  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "MEMORY_BACKEND=redis 需要安装 redis 依赖（pip install redis）"
            ) from exc
        client = redis.Redis.from_url(redis_url, decode_responses=True)
        return cls(client, key_prefix=key_prefix)

    def _prefixed(self, key: str) -> str:
        return f"{self._key_prefix}{key}"

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        encoded = json.dumps(value, ensure_ascii=False)
        ex = ttl_seconds if ttl_seconds is not None and ttl_seconds > 0 else None
        self._client.set(self._prefixed(key), encoded, ex=ex)

    def get(self, key: str) -> Any | None:
        raw = self._client.get(self._prefixed(key))
        if raw is None:
            return None
        text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        try:
            return json.loads(text)
        except ValueError:
            return None

    def delete(self, key: str) -> None:
        self._client.delete(self._prefixed(key))

    def acquire_lock(self, key: str, token: str, ttl_seconds: int) -> bool:
        ex = ttl_seconds if ttl_seconds > 0 else None
        result = self._client.set(self._prefixed(key), token, ex=ex, nx=True)
        return bool(result)

    def release_lock(self, key: str, token: str) -> None:
        prefixed = self._prefixed(key)
        eval_fn = getattr(self._client, "eval", None)
        if callable(eval_fn):
            eval_fn(_RELEASE_LOCK_LUA, 1, prefixed, token)
            return
        raw = self._client.get(prefixed)
        current = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        if current == token:
            self._client.delete(prefixed)


def create_memory_store(settings: Settings | None = None) -> MemoryPort:
    """Create the configured MemoryPort backend (`in_memory` or `redis`)."""
    cfg = settings if settings is not None else get_settings()
    backend = (cfg.memory_backend or "in_memory").strip().lower()
    if backend == "in_memory":
        return InMemoryStore()
    if backend == "redis":
        return RedisMemoryStore.from_url(cfg.redis_url)
    raise ValueError(f"不支持的 MEMORY_BACKEND 配置: {cfg.memory_backend}")
