"""真 SQLite 仓储 + FastAPI 装配的全链路测试。

与 test_sp_api.py（FakeService 冒烟）互补：这里用真 SqlPracticeRepository 落内存 SQLite，
外部端口（视频/课程）仍用 Fake，出题端口用「贴近生产契约」的 Fake（question_id=None，
由仓储生成 uuid），验证「start → submit → history → detail」全链路在真实仓储上正确落库与回读，
并验证复用题不重复入库（组长 P1 验收项）。
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.main import create_app
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.models import Question, QuestionCounts, QuestionType
from contexts.self_practice.infrastructure.repository import SqlPracticeRepository
from contexts.self_practice.interface.dependencies import (
    PracticeActor,
    current_practice_actor,
    get_practice_service,
)
from shared.infrastructure.config import Settings
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import PracticeAnswer, PracticeQuestion
from shared.infrastructure.db.models import PracticeSession as SessionRow
from shared.infrastructure.db.session import create_db_engine
from tests.self_practice.fakes import (
    FakeGradingPort,
    FakePurchasedCoursePort,
    FakeQuestionGenerationPort,
    FakeVideoContentPort,
    PurchasedCourse,
    make_video,
)

STUDENT = "s-real"


class FreshIdGeneration(FakeQuestionGenerationPort):
    """贴近生产 adapter：新题 question_id=None，由仓储生成唯一 uuid。"""

    @staticmethod
    def _fresh(qtype: QuestionType, index: int) -> Question:
        return Question(
            question_id=None,
            video_id="v1",
            type=qtype,
            stem=f"题干-{qtype.value}-{index}",
            options=["a", "b", "c", "d"] if qtype is QuestionType.MULTI_CHOICE else [],
            scenario=None,
            code=None,
            reference_answer=[0] if qtype is QuestionType.MULTI_CHOICE else "参考答案",
            explanation="解析",
        )

    def generate_by_video(self, video, counts: QuestionCounts) -> list[Question]:
        out: list[Question] = []
        for qtype, count in (
            (QuestionType.MULTI_CHOICE, counts.multi_choice),
            (QuestionType.SHORT_ANSWER, counts.short_answer),
            (QuestionType.SCENARIO, counts.scenario),
            (QuestionType.CODE_FILL, counts.code_fill),
        ):
            for _ in range(count):
                out.append(self._fresh(qtype, len(out)))
        return out

    def generate_chapter_exam(self, videos, history_stems=None) -> list[Question]:
        return [self._fresh(QuestionType.MULTI_CHOICE, 0)]


@pytest.fixture
def real_client(tmp_path: Path) -> Iterator[tuple[TestClient, object]]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'sp_real.db'}")
    Base.metadata.create_all(engine)

    app = create_app(settings=Settings(_env_file=None))

    def _build_service() -> PracticeService:
        session = Session(engine)
        video_port = FakeVideoContentPort([make_video("v1")])
        course_port = FakePurchasedCoursePort(PurchasedCourse(course_id="c1", title="课程一"))
        gen_port = FreshIdGeneration()
        grade_port = FakeGradingPort()
        repo = SqlPracticeRepository(session)
        return PracticeService(
            video_content=video_port,
            purchased_course=course_port,
            generation=gen_port,
            grading=grade_port,
            repository=repo,
            min_minutes=45,
            max_minutes=120,
            practice_daily_limit=2,
            exam_daily_limit=1,
            progress_threshold=80.0,
        )

    app.dependency_overrides[current_practice_actor] = lambda: PracticeActor(
        token="tok-real", student_id=STUDENT
    )
    app.dependency_overrides[get_practice_service] = _build_service
    with TestClient(app) as client:
        yield client, engine
    app.dependency_overrides.clear()
    engine.dispose()


def test_full_chain_persists_to_sqlite(real_client) -> None:
    """start 落三表 → submit 写答案 → history/detail 从真库回读。"""
    client, engine = real_client

    start_resp = client.post("/api/v1/practice/start", json={"courseId": "c1", "videoIds": ["v1"]})
    assert start_resp.status_code == 200, start_resp.text
    start_data = start_resp.json()["data"]
    practice_id = start_data["practiceId"]
    assert start_data["sessionType"] == "practice"
    assert len(start_data["questions"]) >= 1
    question_ids = [item["questionId"] for item in start_data["questions"]]
    assert all(question_ids)

    with Session(engine) as check:
        rows = list(check.scalars(select(SessionRow).where(SessionRow.student_id == STUDENT)))
        assert len(rows) == 1
        assert rows[0].practice_id == practice_id
        q_rows = list(
            check.scalars(select(PracticeQuestion).where(PracticeQuestion.course_id == "c1"))
        )
        assert len(q_rows) == len(question_ids)
        assert all(q.origin == "practice" for q in q_rows)

    submit_resp = client.post(
        "/api/v1/practice/submit",
        json={
            "practiceId": practice_id,
            "answers": [{"questionId": qid, "answer": [0]} for qid in question_ids],
        },
    )
    assert submit_resp.status_code == 200, submit_resp.text
    submit_data = submit_resp.json()["data"]
    assert submit_data["totalScore"] >= 0

    with Session(engine) as check:
        answers = list(check.scalars(select(PracticeAnswer)))
        assert len(answers) >= 1

    history_resp = client.get("/api/v1/practice/history")
    assert history_resp.status_code == 200
    history = history_resp.json()["data"]["sessions"]
    assert any(item["practiceId"] == practice_id for item in history)

    detail_resp = client.get(f"/api/v1/practice/{practice_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()["data"]
    assert detail["practiceId"] == practice_id
    assert detail["status"] == "submitted"


def test_second_session_generates_new_questions_without_reuse(real_client) -> None:
    """需求 9.1.3：每次 practice 会话全量新生成，第二次再入库 4 道新题（不复用）。"""
    client, engine = real_client
    for _ in range(2):
        resp = client.post("/api/v1/practice/start", json={"courseId": "c1", "videoIds": ["v1"]})
        assert resp.status_code == 200, resp.text
    with Session(engine) as check:
        q_rows = list(check.scalars(select(PracticeQuestion)))
        # 每次各生成入库 4 题；不复用，故两次共 8 题且 question_id 唯一。
        assert len(q_rows) == 8
        assert len({q.question_id for q in q_rows}) == 8
        assert all(q.origin == "practice" for q in q_rows)
        sessions = list(check.scalars(select(SessionRow)))
        assert len(sessions) == 2
