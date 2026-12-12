"""FR-033 后台学情看板的 SQLAlchemy 只读仓储。

直接查询本地 `practice_*` 表（shared 层模型，允许依赖），只读、不提交、不关闭会话。
admin 侧没有学员外部 token，因此不做外部课程/视频进度查询；统计口径的纯函数
在 domain.analytics_rules，这里只负责查询与行→领域对象映射。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from contexts.admin_console.domain.analytics_models import (
    AnswerDetail,
    PracticeSessionItem,
    StudentSummary,
)
from contexts.admin_console.domain.analytics_rules import overall_accuracy, scored_average
from contexts.admin_console.domain.models import Page
from shared.infrastructure.db.models.practice import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    PracticeSessionQuestion,
)

SUBMITTED = "submitted"


class SqlAnalyticsReadRepository:
    """`AnalyticsReadRepository` 的 SQLAlchemy 只读实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_students(self) -> list[StudentSummary]:
        """按学员聚合已提交会话的作答统计，供多学员对比。"""
        students = (
            self._session.execute(
                select(PracticeSession.student_id)
                .where(PracticeSession.status == SUBMITTED)
                .distinct()
                .order_by(PracticeSession.student_id.asc())
            )
            .scalars()
            .all()
        )
        return [summary for sid in students if (summary := self._summarize(str(sid))) is not None]

    def find_student(self, student_id: str) -> StudentSummary | None:
        exists = self._session.execute(
            select(func.count())
            .select_from(PracticeSession)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.status == SUBMITTED,
            )
        ).scalar_one()
        if not exists:
            return None
        return self._summarize(student_id)

    def _summarize(self, student_id: str) -> StudentSummary | None:
        sessions = self._session.execute(
            select(
                PracticeSession.practice_id,
                PracticeSession.status,
                PracticeSession.session_type,
            ).where(
                PracticeSession.student_id == student_id,
                PracticeSession.status == SUBMITTED,
            )
        ).all()
        if not sessions:
            return None

        answer_rows = self._session.execute(
            select(
                PracticeAnswer.grade_status,
                PracticeAnswer.is_correct,
                PracticeAnswer.score,
                PracticeAnswer.full_score,
                PracticeAnswer.answered_at,
            )
            .join(PracticeSession, PracticeAnswer.practice_id == PracticeSession.practice_id)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.status == SUBMITTED,
            )
        ).all()

        last_active = max((row.answered_at for row in answer_rows if row.answered_at), default=None)
        return StudentSummary(
            student_id=student_id,
            session_count=len(sessions),
            submitted_count=sum(1 for row in sessions if row.status == SUBMITTED),
            answer_count=len(answer_rows),
            overall_accuracy=overall_accuracy(
                [(row.grade_status, row.is_correct) for row in answer_rows]
            ),
            average_score=scored_average(
                [(row.grade_status, row.score, row.full_score) for row in answer_rows]
            ),
            last_active_at=last_active,
        )

    def list_sessions(
        self,
        student_id: str | None,
        session_type: str | None,
        page: int,
        page_size: int,
    ) -> Page[PracticeSessionItem]:
        conditions = []
        if student_id:
            conditions.append(PracticeSession.student_id == student_id)
        if session_type:
            conditions.append(PracticeSession.session_type == session_type)

        count_stmt = select(func.count()).select_from(PracticeSession)
        for cond in conditions:
            count_stmt = count_stmt.where(cond)
        total = self._session.execute(count_stmt).scalar_one()

        stmt = (
            select(
                PracticeSession.practice_id,
                PracticeSession.student_id,
                PracticeSession.session_type,
                PracticeSession.course_id,
                PracticeSession.course_title,
                PracticeSession.status,
                PracticeSession.total_score,
                PracticeSession.full_score,
                PracticeSession.started_at,
            )
            .where(*conditions)
            .order_by(PracticeSession.started_at.desc(), PracticeSession.practice_id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = self._session.execute(stmt).all()
        items = []
        for row in rows:
            qcount = self._session.execute(
                select(func.count())
                .select_from(PracticeSessionQuestion)
                .where(PracticeSessionQuestion.practice_id == row.practice_id)
            ).scalar_one()
            items.append(
                PracticeSessionItem(
                    practice_id=str(row.practice_id),
                    student_id=str(row.student_id),
                    session_type=str(row.session_type),
                    course_id=str(row.course_id or ""),
                    course_title=str(row.course_title or ""),
                    status=str(row.status),
                    total_score=row.total_score,
                    full_score=row.full_score,
                    question_count=int(qcount),
                    created_at=row.started_at.isoformat()
                    if isinstance(row.started_at, datetime)
                    else "",
                )
            )
        return Page(items=tuple(items), total=int(total), page=page, page_size=page_size)

    def list_answers(self, practice_id: str) -> list[AnswerDetail]:
        rows = self._session.execute(
            select(
                PracticeAnswer.answer_id,
                PracticeAnswer.question_id,
                PracticeQuestion.question_type,
                PracticeQuestion.content,
                PracticeAnswer.grade_status,
                PracticeAnswer.is_correct,
                PracticeAnswer.score,
                PracticeAnswer.full_score,
                PracticeAnswer.answered_at,
            )
            .join(PracticeQuestion, PracticeAnswer.question_id == PracticeQuestion.question_id)
            .where(PracticeAnswer.practice_id == practice_id)
            .order_by(PracticeAnswer.answered_at.asc(), PracticeAnswer.answer_id.asc())
        ).all()
        result = []
        for row in rows:
            stem = ""
            if isinstance(row.content, dict):
                stem = str(row.content.get("stem", ""))
            result.append(
                AnswerDetail(
                    answer_id=str(row.answer_id),
                    question_id=str(row.question_id),
                    question_type=str(row.question_type),
                    stem=stem,
                    grade_status=str(row.grade_status or ""),
                    is_correct=None if row.is_correct is None else bool(row.is_correct),
                    score=row.score,
                    full_score=float(row.full_score or 0.0),
                    answered_at=row.answered_at.isoformat()
                    if isinstance(row.answered_at, datetime)
                    else "",
                )
            )
        return result
