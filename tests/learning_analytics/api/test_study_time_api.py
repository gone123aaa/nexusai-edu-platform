"""学习时长 API 测试：camelCase、统一响应、参数校验与错误码（契约 §11）。"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from contexts.learning_analytics.domain.models import (
    StudyHeartbeatResult,
    StudySummary,
)
from contexts.learning_analytics.interface.dependencies import (
    AnalyticsActor,
    current_analytics_actor,
    get_study_time_service,
)
from shared.common.exception.base import MbzUnavailableError
from shared.infrastructure.config import Settings

HEARTBEAT_PATH = "/api/v1/analytics/study-time/heartbeat"
SUMMARY_PATH = "/api/v1/analytics/study-summary"


class FakeStudyTimeService:
    """记录调用参数，按需返回结果或抛出异常。"""

    def __init__(self) -> None:
        self.heartbeat_calls: list[tuple[str, int]] = []
        self.summary_calls: list[str] = []
        self.heartbeat_result = StudyHeartbeatResult(accepted_seconds=15, today_video_seconds=615)
        self.summary_result = StudySummary(
            today_seconds=1200,
            week_seconds=3600,
            month_seconds=7200,
            quarter_seconds=10800,
        )
        self.error: Exception | None = None

    def record_heartbeat(self, student_id: str, seconds: int) -> StudyHeartbeatResult:
        """模拟心跳用例。"""
        self.heartbeat_calls.append((student_id, seconds))
        if self.error is not None:
            raise self.error
        return self.heartbeat_result

    def get_study_summary(self, student_id: str) -> StudySummary:
        """模拟汇总用例。"""
        self.summary_calls.append(student_id)
        if self.error is not None:
            raise self.error
        return self.summary_result


def build_client(
    *, override_actor: bool = True, raise_server_exceptions: bool = True
) -> tuple[TestClient, FakeStudyTimeService]:
    """创建 TestClient，并覆盖装配层。"""
    app = create_app(settings=Settings(_env_file=None))
    service = FakeStudyTimeService()
    app.dependency_overrides[get_study_time_service] = lambda: service
    if override_actor:
        app.dependency_overrides[current_analytics_actor] = lambda: AnalyticsActor(
            token="tok", student_id="s1"
        )
    return TestClient(app, raise_server_exceptions=raise_server_exceptions), service


@pytest.fixture
def api_client() -> Iterator[tuple[TestClient, FakeStudyTimeService]]:
    """带已登录学员的客户端。"""
    client, service = build_client()
    with client as test_client:
        yield test_client, service


def test_heartbeat_returns_camel_case(api_client) -> None:
    client, service = api_client

    response = client.post(
        HEARTBEAT_PATH,
        json={"courseId": "c1", "videoId": "v1", "seconds": 15},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0
    data = body["data"]
    assert data == {"acceptedSeconds": 15, "todayVideoSeconds": 615}
    assert service.heartbeat_calls == [("s1", 15)]


def test_heartbeat_zero_seconds_is_accepted(api_client) -> None:
    client, service = api_client
    service.heartbeat_result = StudyHeartbeatResult(accepted_seconds=0, today_video_seconds=300)

    response = client.post(
        HEARTBEAT_PATH,
        json={"courseId": "c1", "videoId": "v1", "seconds": 0},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"] == {
        "acceptedSeconds": 0,
        "todayVideoSeconds": 300,
    }
    assert service.heartbeat_calls == [("s1", 0)]


@pytest.mark.parametrize(
    "payload",
    [
        {"courseId": "c1", "videoId": "v1", "seconds": 61},
        {"courseId": "c1", "videoId": "v1", "seconds": -1},
        {"courseId": "c1", "videoId": "v1", "seconds": 1.5},
        {"courseId": "c1", "videoId": "v1", "seconds": "10"},
        {"courseId": "", "videoId": "v1", "seconds": 10},
        {"courseId": "c1", "videoId": "   ", "seconds": 10},
        {"courseId": "1" * 65, "videoId": "v1", "seconds": 10},
        {"courseId": "c1", "seconds": 10},
    ],
)
def test_heartbeat_invalid_payload_returns_40000(api_client, payload) -> None:
    client, service = api_client

    response = client.post(HEARTBEAT_PATH, json=payload)

    assert response.status_code == 400, response.text
    assert response.json()["code"] == 40000
    assert service.heartbeat_calls == []


def test_summary_returns_camel_case(api_client) -> None:
    client, service = api_client

    response = client.get(SUMMARY_PATH)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0
    assert body["data"] == {
        "todaySeconds": 1200,
        "weekSeconds": 3600,
        "monthSeconds": 7200,
        "quarterSeconds": 10800,
    }
    assert service.summary_calls == ["s1"]


def test_summary_zero_values(api_client) -> None:
    client, service = api_client
    service.summary_result = StudySummary(0, 0, 0, 0)

    response = client.get(SUMMARY_PATH)

    assert response.status_code == 200, response.text
    assert response.json()["data"] == {
        "todaySeconds": 0,
        "weekSeconds": 0,
        "monthSeconds": 0,
        "quarterSeconds": 0,
    }


def test_missing_token_returns_40101() -> None:
    client, _ = build_client(override_actor=False)

    with client:
        heartbeat = client.post(
            HEARTBEAT_PATH,
            json={"courseId": "c1", "videoId": "v1", "seconds": 10},
        )
        summary = client.get(SUMMARY_PATH)

    assert heartbeat.status_code == 401
    assert heartbeat.json()["code"] == 40101
    assert summary.status_code == 401
    assert summary.json()["code"] == 40101


def test_mbz_unavailable_is_mapped_to_50002(api_client) -> None:
    client, service = api_client
    service.error = MbzUnavailableError("外部课程服务暂时不可用")

    response = client.get(SUMMARY_PATH)

    assert response.status_code == 502
    assert response.json()["code"] == 50002


def test_unexpected_error_is_mapped_to_50000() -> None:
    client, service = build_client(raise_server_exceptions=False)
    service.error = RuntimeError("boom")

    with client:
        response = client.get(SUMMARY_PATH)

    assert response.status_code == 500
    assert response.json()["code"] == 50000
    assert "boom" not in response.text
