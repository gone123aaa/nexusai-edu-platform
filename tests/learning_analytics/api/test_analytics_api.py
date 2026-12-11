"""学情 API 冒烟测试：camelCase、统一响应、路径校验与错误码。

用 Fake `AnalyticsService` 替换装配层，只验证 interface 的行为；
真实编排与统计已由 application / domain 测试覆盖。
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from contexts.learning_analytics.domain.models import (
    AnalyticsOverview,
    LearningProfile,
    MasteryPoint,
    WeakPoint,
)
from contexts.learning_analytics.interface.dependencies import (
    AnalyticsActor,
    current_analytics_actor,
    get_analytics_service,
)
from shared.common.exception.base import ForbiddenError, MbzUnavailableError
from shared.infrastructure.config import Settings

STUDENT_PATH = "/api/v1/analytics/student/s1"


def make_overview() -> AnalyticsOverview:
    """构造一份有数据的学情总览。"""
    return AnalyticsOverview(
        profile=LearningProfile(
            purchased_course_count=1,
            completed_video_count=3,
            total_video_count=8,
            overall_accuracy=0.6667,
            subjective_average_score=0.75,
            last_active_at=datetime(2026, 12, 10, 3, 20, tzinfo=UTC),
        ),
        mastery_trend=[
            MasteryPoint(
                course_id="c1",
                course_title="第五模块：Transformer 热身赛",
                date="2026-12-09",
                accuracy=0.5,
                graded_answer_count=4,
            )
        ],
        weak_points=[
            WeakPoint(
                course_id="c1",
                course_title="第五模块：Transformer 热身赛",
                accuracy=0.4286,
                attribution="建议回看对应视频并针对错题知识点加强练习。",
            )
        ],
    )


class FakeService:
    """记录调用参数，按需返回结果或抛出异常。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.result: AnalyticsOverview = make_overview()
        self.error: Exception | None = None

    def get_student_overview(
        self, student_id: str, current_student_id: str, token: str
    ) -> AnalyticsOverview:
        """模拟应用服务：记录参数并返回预设结果。"""
        self.calls.append((student_id, current_student_id, token))
        if self.error is not None:
            raise self.error
        return self.result


def build_client(*, override_actor: bool = True) -> tuple[TestClient, FakeService]:
    """创建 TestClient，并覆盖装配层。"""
    app = create_app(settings=Settings(_env_file=None))
    service = FakeService()
    app.dependency_overrides[get_analytics_service] = lambda: service
    if override_actor:
        app.dependency_overrides[current_analytics_actor] = lambda: AnalyticsActor(
            token="tok", student_id="s1"
        )
    return TestClient(app), service


@pytest.fixture
def api_client() -> Iterator[tuple[TestClient, FakeService]]:
    """带已登录学员的客户端。"""
    client, service = build_client()
    with client as test_client:
        yield test_client, service


def test_overview_returns_camel_case_and_iso_utc(api_client) -> None:
    client, service = api_client

    response = client.get(STUDENT_PATH)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0
    assert body["message"] == "success"
    data = body["data"]
    assert data["profile"] == {
        "purchasedCourseCount": 1,
        "completedVideoCount": 3,
        "totalVideoCount": 8,
        "overallAccuracy": 0.6667,
        "subjectiveAverageScore": 0.75,
        "lastActiveAt": "2026-12-10T03:20:00+00:00",
    }
    assert data["masteryTrend"][0]["gradedAnswerCount"] == 4
    assert data["weakPoints"][0]["accuracy"] == 0.4286
    assert "purchased_course_count" not in data["profile"]
    assert service.calls == [("s1", "s1", "tok")]


def test_empty_overview_keeps_null_fields(api_client) -> None:
    client, service = api_client
    service.result = AnalyticsOverview(
        profile=LearningProfile(0, 0, 0, None, None, None),
        mastery_trend=[],
        weak_points=[],
    )

    response = client.get(STUDENT_PATH)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["profile"]["overallAccuracy"] is None
    assert data["profile"]["subjectiveAverageScore"] is None
    assert data["profile"]["lastActiveAt"] is None
    assert data["masteryTrend"] == []
    assert data["weakPoints"] == []


def test_forbidden_error_is_mapped_to_40300(api_client) -> None:
    client, service = api_client
    service.error = ForbiddenError("只能查看自己的学情数据")

    response = client.get("/api/v1/analytics/student/s2")

    assert response.status_code == 403
    body = response.json()
    assert body["code"] == 40300
    assert body["message"] == "只能查看自己的学情数据"


def test_mbz_unavailable_is_mapped_to_50002(api_client) -> None:
    client, service = api_client
    service.error = MbzUnavailableError("外部课程服务暂时不可用")

    response = client.get(STUDENT_PATH)

    assert response.status_code == 502
    assert response.json()["code"] == 50002


def test_missing_token_returns_40101() -> None:
    client, _ = build_client(override_actor=False)

    with client:
        response = client.get(STUDENT_PATH)

    assert response.status_code == 401
    assert response.json()["code"] == 40101


def test_overlong_student_id_returns_40000(api_client) -> None:
    client, service = api_client

    response = client.get(f"/api/v1/analytics/student/{'1' * 65}")

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 40000
    assert service.calls == []
