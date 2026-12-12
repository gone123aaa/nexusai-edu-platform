"""`SqlAlchemyStudyTimeStore` 与已提交会话读取的集成测试（临时 SQLite，D-36）。"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from contexts.learning_analytics.infrastructure.repositories import (
    SqlAlchemyPracticeRecordReader,
)
from contexts.learning_analytics.infrastructure.study_time_repository import (
    SqlAlchemyStudyTimeStore,
)
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import (  # noqa: F401  -- 注册全部表
    PracticeSession,
    StudyTimeDaily,
)
from shared.infrastructure.db.session import create_db_engine

TODAY = date(2026, 12, 13)


@pytest.fixture
def engine(tmp_path: Path):
    """创建一份临时 SQLite 数据库。"""
    db_engine = create_db_engine(f"sqlite:///{tmp_path / 'study_time_test.db'}")
    Base.metadata.create_all(db_engine)
    yield db_engine
    db_engine.dispose()


@pytest.fixture
def session(engine):
    """数据库会话。"""
    with Session(engine) as db_session:
        yield db_session


class TestVideoSeconds:
    def test_insert_then_accumulate(self, session: Session):
        store = SqlAlchemyStudyTimeStore(session)

        assert store.add_video_seconds("s1", TODAY, 15, cap=3600) == (15, 15)
        assert store.add_video_seconds("s1", TODAY, 20, cap=3600) == (20, 35)

        assert store.get_video_seconds("s1", TODAY) == 35
        assert store.get_video_seconds("s2", TODAY) == 0

    def test_caps_at_daily_limit(self, session: Session):
        store = SqlAlchemyStudyTimeStore(session)

        assert store.add_video_seconds("s1", TODAY, 30, cap=40) == (30, 30)
        assert store.add_video_seconds("s1", TODAY, 30, cap=40) == (10, 40)
        assert store.add_video_seconds("s1", TODAY, 30, cap=40) == (0, 40)

    def test_zero_seconds_does_not_create_row(self, session: Session):
        store = SqlAlchemyStudyTimeStore(session)

        assert store.add_video_seconds("s1", TODAY, 0, cap=3600) == (0, 0)
        assert session.query(StudyTimeDaily).count() == 0

    def test_cap_zero_never_writes(self, session: Session):
        store = SqlAlchemyStudyTimeStore(session)

        assert store.add_video_seconds("s1", TODAY, 15, cap=0) == (0, 0)
        assert session.query(StudyTimeDaily).count() == 0

    def test_reads_range_inclusive(self, session: Session):
        store = SqlAlchemyStudyTimeStore(session)
        store.add_video_seconds("s1", date(2026, 12, 10), 10, cap=3600)
        store.add_video_seconds("s1", date(2026, 12, 11), 20, cap=3600)
        store.add_video_seconds("s1", date(2026, 12, 12), 30, cap=3600)
        store.add_video_seconds("s2", date(2026, 12, 11), 40, cap=3600)

        assert store.get_video_seconds_by_date("s1", date(2026, 12, 11), date(2026, 12, 12)) == {
            date(2026, 12, 11): 20,
            date(2026, 12, 12): 30,
        }

    def test_first_insert_race_is_retried(self, engine, session: Session, monkeypatch):
        store = SqlAlchemyStudyTimeStore(session)
        original_commit = Session.commit
        injected = {"done": False}

        def commit_with_competing_insert(self) -> None:
            """首次提交前由「另一个标签页」插入同一行，制造唯一键冲突。"""
            if self is session and not injected["done"]:
                injected["done"] = True
                with Session(engine) as other:
                    other.add(
                        StudyTimeDaily(
                            id="other-tab",
                            student_id="s1",
                            stat_date=TODAY,
                            video_seconds=3,
                        )
                    )
                    other.commit()
            original_commit(self)

        monkeypatch.setattr(Session, "commit", commit_with_competing_insert)

        accepted, total = store.add_video_seconds("s1", TODAY, 5, cap=3600)

        assert (accepted, total) == (5, 8)
        assert store.get_video_seconds("s1", TODAY) == 8


def add_session(
    session: Session,
    *,
    practice_id: str,
    started_at: datetime,
    submitted_at: datetime | None,
    student_id: str = "s1",
    session_type: str = "practice",
    status: str = "submitted",
) -> None:
    session.add(
        PracticeSession(
            practice_id=practice_id,
            student_id=student_id,
            course_id="c1",
            course_title="课程一",
            session_type=session_type,
            status=status,
            started_at=started_at,
            submitted_at=submitted_at,
        )
    )
    session.commit()


class TestSubmittedSessions:
    def test_filters_by_student_status_type_and_submit_range(self, session: Session):
        add_session(
            session,
            practice_id="p1",
            started_at=datetime(2026, 12, 12, 2, 0),
            submitted_at=datetime(2026, 12, 12, 2, 10),
        )
        add_session(
            session,
            practice_id="p2",
            started_at=datetime(2026, 12, 12, 3, 0),
            submitted_at=datetime(2026, 12, 12, 3, 10),
            session_type="chapter_exam",
        )
        add_session(
            session,
            practice_id="p3",
            started_at=datetime(2026, 12, 12, 1, 0),
            submitted_at=None,
            status="in_progress",
        )
        add_session(
            session,
            practice_id="p4",
            started_at=datetime(2026, 12, 12, 4, 0),
            submitted_at=datetime(2026, 12, 12, 4, 10),
            session_type="quiz",
        )
        add_session(
            session,
            practice_id="p5",
            started_at=datetime(2026, 12, 12, 5, 0),
            submitted_at=datetime(2026, 12, 12, 5, 10),
            student_id="s2",
        )
        add_session(
            session,
            practice_id="p6",
            started_at=datetime(2026, 12, 11, 5, 0),
            submitted_at=datetime(2026, 12, 11, 5, 10),
        )

        reader = SqlAlchemyPracticeRecordReader(session)
        sessions = reader.list_submitted_sessions(
            "s1",
            ("practice", "chapter_exam"),
            submitted_from=datetime(2026, 12, 12, 0, 0, tzinfo=UTC),
            submitted_to=datetime(2026, 12, 13, 0, 0, tzinfo=UTC),
        )

        assert [item.session_id for item in sessions] == ["p1", "p2"]
        assert sessions[0].started_at == datetime(2026, 12, 12, 2, 0)

    def test_orders_by_submitted_at_then_practice_id(self, session: Session):
        add_session(
            session,
            practice_id="p3",
            started_at=datetime(2026, 12, 12, 1, 0),
            submitted_at=datetime(2026, 12, 12, 3, 0),
        )
        add_session(
            session,
            practice_id="p2",
            started_at=datetime(2026, 12, 12, 1, 0),
            submitted_at=datetime(2026, 12, 12, 2, 0),
        )
        add_session(
            session,
            practice_id="p1",
            started_at=datetime(2026, 12, 12, 1, 0),
            submitted_at=datetime(2026, 12, 12, 2, 0),
        )

        sessions = SqlAlchemyPracticeRecordReader(session).list_submitted_sessions(
            "s1", ("practice",), submitted_from=datetime(2026, 12, 12, 0, 0)
        )

        assert [item.session_id for item in sessions] == ["p1", "p2", "p3"]

    def test_empty_session_types_returns_empty(self, session: Session):
        add_session(
            session,
            practice_id="p1",
            started_at=datetime(2026, 12, 12, 2, 0),
            submitted_at=datetime(2026, 12, 12, 2, 10),
        )

        assert (
            SqlAlchemyPracticeRecordReader(session).list_submitted_sessions(
                "s1", [], submitted_from=datetime(2026, 12, 12, 0, 0)
            )
            == []
        )
