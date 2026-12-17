"""self_practice SQLAlchemy 仓储（一次事务落库，D-24 UTC 时间）。"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from contexts.self_practice.domain.models import (
    GradedAnswer,
    GradeResult,
    GradeStatus,
    PracticeSession,
    PracticeSummary,
    Question,
    QuestionType,
)
from shared.infrastructure.db.models import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSessionQuestion,
    VideoPlayProgress,
)
from shared.infrastructure.db.models import (
    PracticeSession as SessionRow,
)


def _aware_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _question_type(value: str) -> QuestionType:
    try:
        return QuestionType(value)
    except ValueError:
        return QuestionType.MULTI_CHOICE


class SqlLocalVideoProgressReader:
    """读取站内 video_play_progress 表的最高播放进度（0–100）。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_course_max_progress(self, student_id: str, course_id: str) -> dict[str, float]:
        rows = self._session.execute(
            select(
                VideoPlayProgress.video_id,
                VideoPlayProgress.max_progress,
                VideoPlayProgress.position_seconds,
                VideoPlayProgress.duration_seconds,
            ).where(
                VideoPlayProgress.student_id == student_id,
                VideoPlayProgress.course_id == course_id,
            )
        ).all()
        result: dict[str, float] = {}
        for video_id, max_progress, position_seconds, duration_seconds in rows:
            stored = float(max_progress or 0.0)
            dur = float(duration_seconds or 0.0)
            pos = float(position_seconds or 0.0)
            fallback = min(100.0, max(0.0, (pos / dur) * 100.0)) if dur > 0 else 0.0
            result[str(video_id)] = max(stored, fallback)
        return result


class SqlPracticeRepository:
    """基于 shared practice 三张表的仓储实现；会话级事务由外部注入。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def count_sessions_since(self, student_id: str, session_type: str, since_utc: datetime) -> int:
        value = self._session.scalar(
            select(func.count())
            .select_from(SessionRow)
            .where(
                SessionRow.student_id == student_id,
                SessionRow.session_type == session_type,
                SessionRow.started_at >= since_utc.replace(tzinfo=None),
            )
        )
        return int(value or 0)

    def find_reusable_questions(
        self, video_ids: list[str], qtype: QuestionType, limit: int
    ) -> list[Question]:
        rows = list(
            self._session.scalars(
                select(PracticeQuestion)
                .where(
                    PracticeQuestion.video_id.in_(video_ids),
                    PracticeQuestion.question_type == qtype.value,
                    PracticeQuestion.origin == "practice",
                    PracticeQuestion.status == "active",
                )
                .order_by(PracticeQuestion.created_at)
            ).all()
        )
        random.shuffle(rows)
        return [_to_question(row) for row in rows[:limit]]

    def list_course_question_stems(self, student_id: str, course_id: str, limit: int) -> list[str]:
        rows = list(
            self._session.scalars(
                select(PracticeQuestion.content)
                .join(
                    PracticeSessionQuestion,
                    PracticeSessionQuestion.question_id == PracticeQuestion.question_id,
                )
                .join(
                    SessionRow,
                    SessionRow.practice_id == PracticeSessionQuestion.practice_id,
                )
                .where(
                    SessionRow.student_id == student_id,
                    SessionRow.course_id == course_id,
                )
                .order_by(SessionRow.started_at.desc(), PracticeSessionQuestion.sort_order.desc())
                .limit(limit * 2)
            ).all()
        )
        stems: list[str] = []
        seen: set[str] = set()
        for row in rows:
            stem = str(row.get("stem") or "").strip() if isinstance(row, dict) else ""
            if not stem or stem in seen:
                continue
            seen.add(stem)
            stems.append(stem)
            if len(stems) >= limit:
                break
        return stems

    def create_session(
        self, session: PracticeSession, questions: list[Question]
    ) -> PracticeSession:
        row = SessionRow(
            practice_id=session.practice_id,
            student_id=session.student_id,
            course_id=session.course_id,
            course_title=session.course_title,
            chapter_id=session.chapter_id,
            video_ids=list(session.video_ids),
            session_type=session.session_type,
            status=session.status,
            total_score=session.total_score,
            full_score=session.full_score,
            pending_review_count=session.pending_review_count,
            started_at=session.started_at.astimezone(UTC).replace(tzinfo=None),
            submitted_at=(
                session.submitted_at.astimezone(UTC).replace(tzinfo=None)
                if session.submitted_at
                else None
            ),
        )
        self._session.add(row)
        # 考试题不进入复用池：origin 用 session_type 区分（仅 practice 可复用）。
        origin = session.session_type
        for index, question in enumerate(questions):
            # 判断是否为题库中已存在的复用题：查主键，而非仅看 id 是否非空。
            # 已存在则只建会话关联，避免主键冲突；新题才入库。
            candidate_id = question.question_id
            exists_in_db = bool(candidate_id and self._session.get(PracticeQuestion, candidate_id))
            question_id = candidate_id or str(uuid.uuid4())
            object.__setattr__(question, "question_id", question_id)
            if not exists_in_db:
                content = {
                    "stem": question.stem,
                    "options": list(question.options),
                    "scenario": question.scenario,
                    "code": question.code,
                }
                self._session.add(
                    PracticeQuestion(
                        question_id=question_id,
                        video_id=question.video_id,
                        course_id=session.course_id,
                        question_type=question.type.value,
                        content=content,
                        reference_answer=question.reference_answer,
                        explanation=question.explanation,
                        origin=origin,
                        first_practice_id=session.practice_id,
                        status="active",
                    )
                )
            self._session.add(
                PracticeSessionQuestion(
                    practice_id=session.practice_id,
                    question_id=question_id,
                    sort_order=index,
                    video_id=question.video_id,
                )
            )
        self._session.commit()
        return session

    def get_session(self, practice_id: str) -> PracticeSession | None:
        row = self._session.get(SessionRow, practice_id)
        if row is None:
            return None
        return PracticeSession(
            practice_id=row.practice_id,
            student_id=row.student_id,
            course_id=row.course_id,
            course_title=row.course_title,
            chapter_id=row.chapter_id,
            video_ids=list(row.video_ids or []),
            session_type=row.session_type,
            status=row.status,
            started_at=_aware_utc(row.started_at) or datetime.now(UTC),
            submitted_at=_aware_utc(row.submitted_at),
            total_score=row.total_score,
            full_score=row.full_score,
            pending_review_count=row.pending_review_count or 0,
        )

    def get_questions(self, practice_id: str) -> list[Question]:
        rows = list(
            self._session.scalars(
                select(PracticeQuestion)
                .join(
                    PracticeSessionQuestion,
                    PracticeQuestion.question_id == PracticeSessionQuestion.question_id,
                )
                .where(PracticeSessionQuestion.practice_id == practice_id)
                .order_by(PracticeSessionQuestion.sort_order)
            ).all()
        )
        return [_to_question(row) for row in rows]

    def get_answers(self, practice_id: str) -> list[GradedAnswer]:
        rows = list(
            self._session.scalars(
                select(PracticeAnswer)
                .where(PracticeAnswer.practice_id == practice_id)
                .order_by(PracticeAnswer.answered_at)
            ).all()
        )
        return [
            GradedAnswer(
                question_id=row.question_id,
                answer=row.answer_content,
                result=GradeResult(
                    question_id=row.question_id,
                    status=GradeStatus(row.grade_status),
                    is_correct=row.is_correct,
                    score=row.score,
                    full_score=row.full_score,
                    feedback=row.feedback,
                ),
            )
            for row in rows
        ]

    def save_submission(
        self,
        practice_id: str,
        results: list[GradedAnswer],
        total: float,
        full: float,
    ) -> None:
        session = self.get_session(practice_id)
        if session is None:
            return
        for item in results:
            self._session.add(
                PracticeAnswer(
                    answer_id=str(uuid.uuid4()),
                    practice_id=practice_id,
                    question_id=item.question_id,
                    student_id=session.student_id,
                    answer_content=item.answer,
                    grade_status=item.result.status.value,
                    is_correct=item.result.is_correct,
                    score=item.result.score,
                    full_score=item.result.full_score,
                    feedback=item.result.feedback,
                    answered_at=datetime.now(UTC).replace(tzinfo=None),
                )
            )
        row = self._session.get(SessionRow, practice_id)
        if row is not None:
            row.status = "submitted"
            row.submitted_at = datetime.now(UTC).replace(tzinfo=None)
            row.total_score = total
            row.full_score = full
            row.pending_review_count = sum(
                1 for item in results if item.result.status is GradeStatus.PENDING_REVIEW
            )
        self._session.commit()

    def list_history(self, student_id: str, session_type: str | None) -> list[PracticeSummary]:
        statement = (
            select(SessionRow)
            .where(SessionRow.student_id == student_id, SessionRow.status == "submitted")
            .order_by(SessionRow.started_at.desc())
        )
        if session_type is not None:
            statement = statement.where(SessionRow.session_type == session_type)
        rows = list(self._session.scalars(statement).all())
        return [
            PracticeSummary(
                practice_id=row.practice_id,
                session_type=row.session_type,
                course_title=row.course_title,
                status=row.status,
                started_at=_aware_utc(row.started_at) or datetime.now(UTC),
                submitted_at=_aware_utc(row.submitted_at),
                total_score=row.total_score,
                full_score=row.full_score,
                pending_review_count=row.pending_review_count or 0,
            )
            for row in rows
        ]


def _to_question(row: PracticeQuestion) -> Question:
    content = row.content if isinstance(row.content, dict) else {}
    # reference_answer 是 SQLAlchemy JSON 列，驱动已自动反序列化，无需再次 json.loads。
    reference = row.reference_answer
    return Question(
        question_id=row.question_id,
        video_id=row.video_id,
        type=_question_type(row.question_type),
        stem=str(content.get("stem") or ""),
        options=list(content.get("options") or []),
        scenario=content.get("scenario"),
        code=content.get("code"),
        reference_answer=reference,
        explanation=row.explanation,
    )
