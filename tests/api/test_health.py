from fastapi import Query
from fastapi.testclient import TestClient

from api.main import create_app
from shared.common.exception.base import BadRequestError, RateLimitError
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.config import Settings


def test_health_returns_unified_ok_and_trace_id(api_client: TestClient) -> None:
    response = api_client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == ErrorCode.SUCCESS
    assert body["message"] == "success"
    assert body["data"] == {"status": "ok"}
    assert body["traceId"]
    assert response.headers["X-Trace-Id"] == body["traceId"]


def test_health_propagates_incoming_trace_id(api_client: TestClient) -> None:
    response = api_client.get("/health", headers={"X-Trace-Id": "trace-abc-123"})
    assert response.status_code == 200
    assert response.json()["traceId"] == "trace-abc-123"
    assert response.headers["X-Trace-Id"] == "trace-abc-123"


def test_app_exception_returns_unified_error_envelope(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    @app.get("/_test/quota")
    def _quota() -> None:
        raise RateLimitError("今日练习次数已用完", data={"limit": 2})

    @app.get("/_test/duration")
    def _duration() -> None:
        raise BadRequestError(
            "所选时长不足 45 分钟",
            code=ErrorCode.PRACTICE_DURATION_OUT_OF_RANGE,
            data={"selectedMinutes": 30},
        )

    client = TestClient(app)
    r1 = client.get("/_test/quota")
    assert r1.status_code == 429
    assert r1.json()["code"] == ErrorCode.DAILY_QUOTA_EXCEEDED
    assert r1.json()["data"] == {"limit": 2}
    assert r1.json()["traceId"] == r1.headers["X-Trace-Id"]

    r2 = client.get("/_test/duration")
    assert r2.status_code == 400
    assert r2.json()["code"] == ErrorCode.PRACTICE_DURATION_OUT_OF_RANGE
    assert r2.json()["data"] == {"selectedMinutes": 30}


def test_validation_error_returns_bad_request_code(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    @app.get("/_test/validate")
    def _validate(count: int = Query(..., ge=1)) -> dict[str, int]:
        return {"count": count}

    client = TestClient(app)
    response = client.get("/_test/validate?count=0")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == ErrorCode.BAD_REQUEST
    assert body["data"]["errors"]
    assert body["traceId"]


def test_unexpected_exception_hides_internal_details(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    @app.get("/_test/crash")
    def _crash() -> None:
        raise RuntimeError("secret-db-password-leak")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/_test/crash")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == ErrorCode.INTERNAL
    assert "secret-db-password-leak" not in response.text
    assert body["traceId"]
    assert response.headers["X-Trace-Id"] == body["traceId"]


def test_not_found_returns_unified_error(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == ErrorCode.NOT_FOUND
    assert body["traceId"]
