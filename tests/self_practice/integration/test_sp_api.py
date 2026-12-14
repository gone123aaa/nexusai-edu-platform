"""self_practice 6 个 API 的接口层冒烟：camelCase / 统一响应 / 参数校验。"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from contexts.self_practice.application.dtos import (
    AvailableVideosResult,
    DetailResult,
    FrontendQuestion,
    HistoryItem,
    HistoryResult,
    ResultItem,
    StartResult,
    SubmitResult,
    VideoListItem,
)
from contexts.self_practice.domain.models import GradeStatus
from contexts.self_practice.interface.dependencies import (
    PracticeActor,
    current_practice_actor,
    get_practice_service,
)
from shared.infrastructure.config import Settings


class FakeService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def available_videos(self, *args, **kwargs):
        self.calls.append(("available_videos", args))
        return AvailableVideosResult(
            course_title="课程一",
            videos=[
                VideoListItem(
                    video_id="v1", title="视频一", sort=1, duration_seconds=3000.0, completed=True
                )
            ],
        )

    def start(self, *args):
        self.calls.append(("start", args))
        return StartResult(
            practice_id="p1",
            session_type="practice",
            total_duration_seconds=3000.0,
            questions=[
                FrontendQuestion(
                    question_id="q1",
                    video_id="v1",
                    type="indefinite",
                    stem="题干",
                    options=["a", "b", "c", "d"],
                    scenario=None,
                    code=None,
                )
            ],
            warnings=[],
        )

    def chapter_exam(self, *args):
        self.calls.append(("chapter_exam", args))
        return StartResult(
            practice_id="p2",
            session_type="chapter_exam",
            total_duration_seconds=0,
            questions=[],
            warnings=[],
        )

    def submit(self, *args):
        self.calls.append(("submit", args))
        return SubmitResult(
            practice_id="p1",
            total_score=1.0,
            full_score=1.0,
            pending_review_count=0,
            results=[
                ResultItem(
                    question_id="q1",
                    type="indefinite",
                    stem="题干",
                    options=["a", "b", "c", "d"],
                    scenario=None,
                    code=None,
                    answer=[0],
                    status=GradeStatus.GRADED,
                    is_correct=True,
                    score=1.0,
                    full_score=1.0,
                    feedback="正确",
                    reference_answer=[0],
                    explanation="解析",
                )
            ],
        )

    def history(self, *args):
        self.calls.append(("history", args))
        return HistoryResult(
            sessions=[
                HistoryItem(
                    practice_id="p1",
                    session_type="practice",
                    course_title="课程一",
                    started_at=datetime(2026, 12, 11, 9, tzinfo=UTC),
                    submitted_at=datetime(2026, 12, 11, 10, tzinfo=UTC),
                    total_score=1.0,
                    full_score=1.0,
                    status="submitted",
                )
            ]
        )

    def detail(self, *args):
        self.calls.append(("detail", args))
        return DetailResult(
            practice_id="p1",
            session_type="practice",
            course_title="课程一",
            status="submitted",
            started_at=datetime(2026, 12, 11, 9, tzinfo=UTC),
            submitted_at=datetime(2026, 12, 11, 10, tzinfo=UTC),
            total_score=1.0,
            full_score=1.0,
            pending_review_count=0,
            results=[],
        )


@pytest.fixture
def api_client() -> Iterator[tuple[TestClient, FakeService]]:
    app = create_app(settings=Settings(_env_file=None))
    service = FakeService()
    app.dependency_overrides[current_practice_actor] = lambda: PracticeActor(
        token="tok", student_id="s1"
    )
    app.dependency_overrides[get_practice_service] = lambda: service
    with TestClient(app) as client:
        yield client, service
    app.dependency_overrides.clear()


def test_available_videos_camel_case(api_client) -> None:
    client, service = api_client
    response = client.get("/api/v1/practice/available-videos?courseId=c1")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["courseTitle"] == "课程一"
    assert body["data"]["videos"][0]["videoId"] == "v1"
    assert body["data"]["videos"][0]["durationSeconds"] == 3000.0
    assert service.calls[-1] == ("available_videos", ("tok", "c1"))


def test_start_and_chapter_exam(api_client) -> None:
    client, service = api_client
    started = client.post("/api/v1/practice/start", json={"courseId": "c1", "videoIds": ["v1"]})
    assert started.status_code == 200, started.text
    assert started.json()["data"]["sessionType"] == "practice"
    assert started.json()["data"]["questions"][0]["questionId"] == "q1"
    assert "referenceAnswer" not in started.json()["data"]["questions"][0]

    exam = client.post("/api/v1/practice/chapter-exam", json={"courseId": "c1"})
    assert exam.status_code == 200, exam.text
    assert exam.json()["data"]["sessionType"] == "chapter_exam"
    assert service.calls[-1] == ("chapter_exam", ("tok", "s1", "c1", None))


def test_submit_history_detail(api_client) -> None:
    client, service = api_client
    submitted = client.post(
        "/api/v1/practice/submit",
        json={"practiceId": "p1", "answers": [{"questionId": "q1", "answer": [0]}]},
    )
    assert submitted.status_code == 200, submitted.text
    data = submitted.json()["data"]
    assert data["pendingReviewCount"] == 0
    assert data["results"][0]["isCorrect"] is True
    assert service.calls[-1] == (
        "submit",
        ("tok", "s1", "p1", [{"questionId": "q1", "answer": [0]}]),
    )

    history = client.get("/api/v1/practice/history?sessionType=practice")
    assert history.status_code == 200, history.text
    assert history.json()["data"]["sessions"][0]["practiceId"] == "p1"
    assert history.json()["data"]["sessions"][0]["startedAt"].endswith("+00:00")

    detail = client.get("/api/v1/practice/p1")
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["courseTitle"] == "课程一"
    assert service.calls[-1] == ("detail", ("tok", "s1", "p1"))


def test_validation_error_uses_bad_request_code(api_client) -> None:
    client, _ = api_client
    response = client.post("/api/v1/practice/start", json={"courseId": "c1", "videoIds": []})

    assert response.status_code == 400
    assert response.json()["code"] == 40000
