"""FR-033 后台学情看板：统计口径、只读接口与角色权限测试。"""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from contexts.admin_console.domain.analytics_rules import (
    is_counted,
    overall_accuracy,
    scored_average,
)
from shared.infrastructure.db.models import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    PracticeSessionQuestion,
)

BASE = "/api/v1/admin/analytics"


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/admin/auth/login", json={"username": username, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['token']}"}


def _seed_practice(engine) -> None:
    now = datetime(2026, 12, 10, 10, 0, 0)
    with Session(engine) as s:
        s.add_all(
            [
                PracticeSession(
                    practice_id="p-001",
                    student_id="stu-1",
                    course_id="c-1",
                    course_title="Python 入门",
                    session_type="practice",
                    status="submitted",
                    total_score=1.5,
                    full_score=2.0,
                    started_at=now,
                    submitted_at=now + timedelta(minutes=10),
                ),
                PracticeSession(
                    practice_id="p-002",
                    student_id="stu-2",
                    course_id="c-1",
                    course_title="Python 入门",
                    session_type="chapter_exam",
                    status="submitted",
                    total_score=0.5,
                    full_score=1.0,
                    started_at=now + timedelta(hours=1),
                    submitted_at=now + timedelta(hours=1, minutes=10),
                ),
                PracticeSession(
                    practice_id="p-003",
                    student_id="stu-1",
                    course_id="c-2",
                    course_title="未提交",
                    session_type="practice",
                    status="in_progress",
                    started_at=now + timedelta(hours=2),
                ),
            ]
        )
        s.add_all(
            [
                PracticeQuestion(
                    question_id="q-1",
                    course_id="c-1",
                    question_type="single_choice",
                    content={"stem": "1+1=?"},
                    reference_answer="2",
                    first_practice_id="p-001",
                ),
                PracticeQuestion(
                    question_id="q-2",
                    course_id="c-1",
                    question_type="short_answer",
                    content={"stem": "简述 Python"},
                    reference_answer="...",
                    first_practice_id="p-001",
                ),
            ]
        )
        s.add_all(
            [
                PracticeSessionQuestion(practice_id="p-001", question_id="q-1", sort_order=0),
                PracticeSessionQuestion(practice_id="p-001", question_id="q-2", sort_order=1),
                PracticeSessionQuestion(practice_id="p-002", question_id="q-1", sort_order=0),
            ]
        )
        s.add_all(
            [
                PracticeAnswer(
                    answer_id="a-1",
                    practice_id="p-001",
                    question_id="q-1",
                    student_id="stu-1",
                    answer_content="2",
                    grade_status="graded",
                    is_correct=True,
                    score=1.0,
                    full_score=1.0,
                    answered_at=now + timedelta(minutes=2),
                ),
                PracticeAnswer(
                    answer_id="a-2",
                    practice_id="p-001",
                    question_id="q-2",
                    student_id="stu-1",
                    answer_content="...",
                    grade_status="graded",
                    is_correct=False,
                    score=0.5,
                    full_score=1.0,
                    answered_at=now + timedelta(minutes=4),
                ),
                PracticeAnswer(
                    answer_id="a-3",
                    practice_id="p-002",
                    question_id="q-1",
                    student_id="stu-2",
                    answer_content="3",
                    grade_status="pending_review",
                    is_correct=None,
                    score=None,
                    full_score=1.0,
                    answered_at=now + timedelta(hours=1, minutes=2),
                ),
            ]
        )
        s.commit()


def test_analytics_rules_counting() -> None:
    assert is_counted("graded", True) is True
    assert is_counted("graded", False) is True
    assert is_counted("pending_review", None) is False
    assert overall_accuracy([("graded", True), ("graded", False), ("pending_review", None)]) == 0.5
    assert overall_accuracy([("pending_review", None)]) is None
    assert scored_average([("graded", 1.0, 2.0), ("graded", 0.5, 1.0)]) == 0.5


def test_students_comparison_and_detail(admin_client: TestClient, admin_engine) -> None:
    _seed_practice(admin_engine)
    headers = _login(admin_client, "admin", "Admin@123456")

    resp = admin_client.get(f"{BASE}/students", headers=headers)
    assert resp.status_code == 200, resp.text
    items = resp.json()["data"]["items"]
    assert [item["studentId"] for item in items] == ["stu-1", "stu-2"]
    stu1 = items[0]
    assert stu1["submittedCount"] == 1  # 仅 p-001 已提交；p-003 是 in_progress
    assert stu1["overallAccuracy"] == 0.5  # a-1 对、a-2 错


def test_sessions_and_answers(admin_client: TestClient, admin_engine) -> None:
    _seed_practice(admin_engine)
    headers = _login(admin_client, "teacher", "Teacher@123456")

    sessions = admin_client.get(f"{BASE}/practice-sessions", headers=headers)
    assert sessions.status_code == 200, sessions.text
    data = sessions.json()["data"]
    assert data["total"] == 3  # 含未提交会话（看板展示全部记录）
    assert data["items"][0]["sessionType"] in {"practice", "chapter_exam"}

    filtered = admin_client.get(
        f"{BASE}/practice-sessions", params={"studentId": "stu-1"}, headers=headers
    )
    assert filtered.json()["data"]["total"] == 2

    answers = admin_client.get(f"{BASE}/practice-sessions/p-001/answers", headers=headers)
    assert answers.status_code == 200, answers.text
    detail = answers.json()["data"]["items"]
    assert [a["answerId"] for a in detail] == ["a-1", "a-2"]
    assert detail[0]["isCorrect"] is True
    assert detail[0]["stem"] == "1+1=?"
    assert detail[1]["isCorrect"] is False


def test_role_guard_sales_forbidden(admin_client: TestClient, admin_engine) -> None:
    _seed_practice(admin_engine)
    headers = _login(admin_client, "sales", "Sales@123456")
    resp = admin_client.get(f"{BASE}/students", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["code"] == 40300
