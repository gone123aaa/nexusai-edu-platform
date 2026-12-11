import pytest

from shared.infrastructure.config import Settings
from shared.infrastructure.memory.in_memory import InMemoryStore
from shared.infrastructure.memory.redis_store import RedisMemoryStore, create_memory_store


class _FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, tuple[str, int | None]] = {}

    def set(self, name: str, value: str, ex: int | None = None) -> None:
        self.data[name] = (value, ex)

    def get(self, name: str) -> str | None:
        entry = self.data.get(name)
        return entry[0] if entry is not None else None

    def delete(self, *names: str) -> None:
        for name in names:
            self.data.pop(name, None)


def test_redis_memory_store_round_trip_with_ttl_and_prefix() -> None:
    fake = _FakeRedis()
    store = RedisMemoryStore(fake, key_prefix="test:")

    payload = {"turns": [{"role": "user", "content": "什么是注意力机制"}], "count": 1}
    store.set("conv:1", payload, ttl_seconds=7200)

    assert "test:conv:1" in fake.data
    assert fake.data["test:conv:1"][1] == 7200
    assert store.get("conv:1") == payload

    store.delete("conv:1")
    assert store.get("conv:1") is None


def test_redis_memory_store_ignores_non_positive_ttl_and_corrupt_json() -> None:
    fake = _FakeRedis()
    store = RedisMemoryStore(fake)

    store.set("k", ["a", "b"], ttl_seconds=0)
    assert fake.data["mbz:k"][1] is None
    assert store.get("k") == ["a", "b"]

    fake.data["mbz:bad"] = ("{not-json", None)
    assert store.get("bad") is None


def test_create_memory_store_defaults_to_in_memory() -> None:
    store = create_memory_store(Settings(memory_backend="in_memory"))
    assert isinstance(store, InMemoryStore)


def test_create_memory_store_rejects_unknown_backend() -> None:
    with pytest.raises(ValueError, match="MEMORY_BACKEND"):
        create_memory_store(Settings(memory_backend="memcached"))
