import httpx
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from api.main import create_app
from shared.common.exception.base import MbzTokenExpiredError, MbzUnavailableError
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.config import Settings
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.external.mbz_identity import (
    MbzIdentityResolver,
    StudentIdentity,
    current_student,
)
from shared.infrastructure.memory.in_memory import InMemoryStore


def _make_client(handler: object) -> MbzClient:
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return MbzClient(
        base_url="https://www.mbz-edu.cn",
        timeout_seconds=5,
        http_client=httpx.Client(transport=transport),
    )


def test_mbz_client_converts_19_digit_video_id_to_string() -> None:
    seen_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "success": True,
                "code": 20000,
                "message": "成功",
                "data": {"items": [{"id": 2038618646899777537, "duration": 431.019}]},
            },
        )

    client = _make_client(handler)
    data = client.post("/eduvod/video/getFrontVideoList/1947866074820304898/1/15", token="tok-1")
    assert seen_headers["token"] == "tok-1"
    assert data["items"][0]["id"] == "2038618646899777537"
    assert isinstance(data["items"][0]["id"], str)


def test_mbz_client_handles_expired_token_and_server_errors() -> None:
    expired_client = _make_client(
        lambda _req: httpx.Response(
            200,
            json={
                "success": False,
                "code": 20081,
                "message": "登陆凭证过期，请重新登录",
                "data": {},
            },
        )
    )
    with pytest.raises(MbzTokenExpiredError):
        expired_client.get("/educenter/member/getMemberInfo", token="old")

    down_client = _make_client(lambda _req: httpx.Response(503, text="Service Unavailable"))
    with pytest.raises(MbzUnavailableError):
        down_client.get("/educenter/member/getMemberInfo", token="tok")


def test_identity_resolver_caches_and_strips_sensitive_fields() -> None:
    call_count = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(
            200,
            json={
                "success": True,
                "code": 20000,
                "message": "成功",
                "data": {
                    "userInfo": {
                        "id": "2130590656793587714",
                        "nickname": "测试学员",
                        "isVip": 1,
                        "mobile": "17696761346",
                        "password": "hashed-password",
                        "openid": "wx-openid",
                    }
                },
            },
        )

    resolver = MbzIdentityResolver(
        client=_make_client(handler),
        cache=InMemoryStore(),
        cache_seconds=300,
    )
    first = resolver.resolve("valid-token")
    second = resolver.resolve("valid-token")
    assert call_count == 1
    assert (
        first
        == second
        == StudentIdentity(
            student_id="2130590656793587714",
            nickname="测试学员",
            is_vip=True,
        )
    )
    assert not hasattr(first, "password")
    assert not hasattr(first, "openid")
    assert not hasattr(first, "mobile")

    with pytest.raises(MbzTokenExpiredError):
        resolver.resolve(None)


def test_current_student_dependency_missing_token_returns_40101(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    @app.get("/_test/me")
    def _me(student: StudentIdentity = Depends(current_student)) -> dict[str, str]:
        return {"studentId": student.student_id}

    client = TestClient(app)
    resp = client.get("/_test/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == ErrorCode.MBZ_TOKEN_INVALID
