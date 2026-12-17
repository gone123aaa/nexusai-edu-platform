"""Read-only SQLAlchemy adapter deriving a student's weakness profile from practice records."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.teaching_assistant.domain.models import (
    StudentWeaknessProfile,
    WeakCourseSummary,
    WrongQuestionSummary,
)
from shared.infrastructure.db.models.practice import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)

# Aligned with learning_analytics FR-024 / D-37 statistical boundaries.
_INCLUDED_SESSION_TYPES: tuple[str, ...] = ("practice", "chapter_exam")
_SUBMITTED_STATUS = "submitted"
_GRADED_STATUS = "graded"
_WEAK_ACCURACY_THRESHOLD = 0.6
_WEAK_COURSE_LIMIT = 3
_MAX_WRONG_QUESTIONS = 5
_MAX_TEXT_CHARS = 120


class SqlAlchemyStudentWeaknessReader:
    """Read-only `StudentWeaknessPort` over persisted practice/exam tables."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_weakness_profile(
        self,
        student_id: str,
        *,
        course_id: str | None = None,
    ) -> StudentWeaknessProfile:
        statement = (
            select(
                PracticeSession.course_id,
                PracticeSession.course_title,
                PracticeQuestion.video_id,
                PracticeQuestion.question_type,
                PracticeQuestion.content,
                PracticeAnswer.is_correct,
                PracticeAnswer.feedback,
            )
            .join(PracticeSession, PracticeAnswer.practice_id == PracticeSession.practice_id)
            .join(PracticeQuestion, PracticeAnswer.question_id == PracticeQuestion.question_id)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.status == _SUBMITTED_STATUS,
                PracticeSession.session_type.in_(_INCLUDED_SESSION_TYPES),
                PracticeAnswer.grade_status == _GRADED_STATUS,
                PracticeAnswer.is_correct.is_not(None),
            )
            .order_by(PracticeAnswer.answered_at.desc(), PracticeAnswer.answer_id.desc())
        )
        rows = self._session.execute(statement).all()
        if not rows:
            return StudentWeaknessProfile()

        course_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # [graded, wrong]
        course_titles: dict[str, str] = {}
        wrong_current: list[WrongQuestionSummary] = []
        wrong_other: list[WrongQuestionSummary] = []
        seen_stems: set[tuple[str, str]] = set()
        target_course = (course_id or "").strip() or None

        for row in rows:
            cid = str(row.course_id or "").strip()
            if not cid:
                continue
            title = str(row.course_title or "").strip()
            if title and cid not in course_titles:
                course_titles[cid] = title

            stats = course_stats[cid]
            stats[0] += 1
            if row.is_correct is False:
                stats[1] += 1
                stem = _extract_stem(row.content)
                if not stem:
                    continue
                dedupe_key = (cid, stem)
                if dedupe_key in seen_stems:
                    continue
                seen_stems.add(dedupe_key)
                summary = WrongQuestionSummary(
                    course_id=cid,
                    course_title=title or course_titles.get(cid, ""),
                    video_id=str(row.video_id) if row.video_id else None,
                    question_type=str(row.question_type or ""),
                    stem=stem,
                    feedback=_clip_text(str(row.feedback or ""), _MAX_TEXT_CHARS),
                )
                if target_course and cid == target_course:
                    wrong_current.append(summary)
                else:
                    wrong_other.append(summary)

        weak_courses: list[WeakCourseSummary] = []
        for cid, (graded_count, wrong_count) in course_stats.items():
            if graded_count <= 0:
                continue
            accuracy = (graded_count - wrong_count) / graded_count
            if accuracy < _WEAK_ACCURACY_THRESHOLD:
                weak_courses.append(
                    WeakCourseSummary(
                        course_id=cid,
                        course_title=course_titles.get(cid, ""),
                        accuracy=accuracy,
                        graded_count=graded_count,
                        wrong_count=wrong_count,
                    )
                )

        weak_courses.sort(
            key=lambda item: (
                0 if target_course and item.course_id == target_course else 1,
                item.accuracy,
                item.course_id,
            )
        )
        selected_wrong = (wrong_current + wrong_other)[:_MAX_WRONG_QUESTIONS]
        total_graded = sum(stats[0] for stats in course_stats.values())
        return StudentWeaknessProfile(
            weak_courses=tuple(weak_courses[:_WEAK_COURSE_LIMIT]),
            recent_wrong_questions=tuple(selected_wrong),
            total_graded_count=total_graded,
        )


def _extract_stem(content: Any) -> str:
    if not isinstance(content, dict):
        return ""
    raw_stem = content.get("stem")
    if not isinstance(raw_stem, str):
        return ""
    return _clip_text(raw_stem, _MAX_TEXT_CHARS)


def _clip_text(text: str, limit: int) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "…"
