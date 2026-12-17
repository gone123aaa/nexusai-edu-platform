from pathlib import Path

from sqlalchemy.orm import sessionmaker

from contexts.learning_analytics.infrastructure.repositories import (
    SqlAlchemyLocalVideoProgressReader,
    SqlAlchemyPracticeRecordReader,
)
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.infrastructure.repository import SqlPracticeRepository
from scripts.seed_student_records import CourseSpec, seed_student_records
from shared.infrastructure.db.session import create_db_engine, init_db


def test_seed_student_records_full_chain_reviewable_and_analytics_ready(tmp_path: Path) -> None:
    db_path = tmp_path / "seed_verify.db"
    engine = create_db_engine(f"sqlite:///{db_path}")
    init_db(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    courses = [
        CourseSpec(
            course_id="course-501",
            title="第五模块：Transformer热身赛",
            video_ids=[f"vid-{i}" for i in range(1, 9)],
            video_durations={f"vid-{i}": 600.0 for i in range(1, 9)},
        ),
        CourseSpec(
            course_id="course-502",
            title="第六模块：大模型微调实战",
            video_ids=[f"vid-b-{i}" for i in range(1, 7)],
            video_durations={f"vid-b-{i}": 540.0 for i in range(1, 7)},
        ),
    ]

    with factory() as db:
        first = seed_student_records(db, student_id="stu-real-01", courses=courses, reset=True)
        # Re-running without reset is idempotent
        second = seed_student_records(db, student_id="stu-real-01", courses=courses, reset=False)
        assert len(first["sessions"]) == len(second["sessions"]) == 7

        repo = SqlPracticeRepository(db)
        service = PracticeService(
            video_content=None,  # type: ignore[arg-type]
            generation=None,  # type: ignore[arg-type]
            grading=None,
            repository=repo,
        )

        practice_history = service.history("stu-real-01", "practice")
        exam_history = service.history("stu-real-01", "chapter_exam")
        assert len(practice_history.sessions) == 6
        assert len(exam_history.sessions) == 1

        # Every single session can be opened in review detail with full 100-point scale
        for item in [*practice_history.sessions, *exam_history.sessions]:
            detail = service.detail("tok", "stu-real-01", item.practice_id)
            assert detail.full_score == 100.0
            assert detail.total_score is not None and 0 < detail.total_score <= 100.0
            assert len(detail.results) in (14, 27)
            for q in detail.results:
                assert q.stem
                assert q.feedback
                assert q.explanation

        # Analytics reader sees all graded answers cleanly
        analytics_reader = SqlAlchemyPracticeRecordReader(db)
        answers = analytics_reader.list_submitted_answers(
            "stu-real-01", ("practice", "chapter_exam")
        )
        assert len(answers) == 6 * 14 + 27

        # Video progress reader sees seeded progress
        progress_reader = SqlAlchemyLocalVideoProgressReader(db)
        progress_map = progress_reader.get_student_max_progress("stu-real-01")
        assert len(progress_map) == 14
