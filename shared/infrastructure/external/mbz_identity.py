import hashlib
from dataclasses import dataclass

from fastapi import Header

from shared.common.exception.base import MbzTokenExpiredError, MbzUnavailableError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.memory.in_memory import InMemoryStore
from shared.infrastructure.memory.port import MemoryPort

_MEMBER_INFO_PATH = "/educenter/member/getMemberInfo"


@dataclass(frozen=True)
class StudentIdentity:
    """Minimal authenticated student identity (discards mobile/password/openid; D-27)."""

    student_id: str
    nickname: str
    is_vip: bool


class MbzIdentityResolver:
    """Resolve X-Mbz-Token to StudentIdentity with short-lived in-process caching (D-07)."""

    def __init__(
        self,
        client: MbzClient,
        cache: MemoryPort | None = None,
        *,
        cache_seconds: int = 300,
    ) -> None:
        self._client = client
        self._cache = cache if cache is not None else InMemoryStore()
        self._cache_seconds = cache_seconds

    def resolve(self, token: str | None) -> StudentIdentity:
        raw_token = (token or "").strip()
        if not raw_token:
            raise MbzTokenExpiredError("缺少学员登录凭证")

        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        cache_key = f"mbz_identity:{digest}"
        cached = self._cache.get(cache_key)
        if isinstance(cached, StudentIdentity):
            return cached

        data = self._client.get(_MEMBER_INFO_PATH, token=raw_token)
        user_info = data.get("userInfo") if isinstance(data, dict) else None
        if not isinstance(user_info, dict) or not user_info.get("id"):
            raise MbzUnavailableError("无法解析学员身份信息")

        identity = StudentIdentity(
            student_id=str(user_info["id"]),
            nickname=str(user_info.get("nickname") or ""),
            is_vip=bool(user_info.get("isVip")),
        )
        self._cache.set(cache_key, identity, ttl_seconds=self._cache_seconds)
        return identity


_default_resolver: MbzIdentityResolver | None = None


def get_identity_resolver(settings: Settings | None = None) -> MbzIdentityResolver:
    global _default_resolver
    if _default_resolver is None:
        cfg = settings if settings is not None else get_settings()
        _default_resolver = MbzIdentityResolver(
            client=MbzClient.from_settings(cfg),
            cache=InMemoryStore(),
            cache_seconds=cfg.mbz_identity_cache_seconds,
        )
    return _default_resolver


def reset_identity_resolver() -> None:
    global _default_resolver
    _default_resolver = None


def current_student(
    x_mbz_token: str | None = Header(default=None, alias="X-Mbz-Token"),
) -> StudentIdentity:
    """FastAPI dependency returning the authenticated student from X-Mbz-Token."""
    return get_identity_resolver().resolve(x_mbz_token)
