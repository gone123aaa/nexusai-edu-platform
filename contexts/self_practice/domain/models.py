"""self_practice 领域共享类型。

对齐 `docs/contracts/ports.md` §2 的冻结定义。题型枚举与映射从 shared 单一来源
re-export（D-13，2026-12-10 修订），本模块不再本地定义题型字符串。

所有类型为 frozen dataclass：领域对象构造后不可变，避免编排过程中被意外改写。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from shared.common.constants.question_types import (
    FRONTEND_QUESTION_TYPE as FRONTEND_TYPE,
)
from shared.common.constants.question_types import (
    OBJECTIVE_QUESTION_TYPES,
    SUBJECTIVE_QUESTION_TYPES,
    QuestionType,
    to_frontend_question_type,
)

__all__ = [
    "FRONTEND_TYPE",
    "OBJECTIVE_QUESTION_TYPES",
    "SUBJECTIVE_QUESTION_TYPES",
    "QuestionType",
    "to_frontend_question_type",
    "GradeStatus",
    "QuestionCounts",
    "VideoContent",
    "Question",
    "GradeResult",
    "DurationCheck",
    "PurchasedCourse",
    "PracticeSession",
    "GradedAnswer",
    "PracticeSummary",
]


class GradeStatus(StrEnum):
    """批改状态：批改异常 ≠ 判错（ACC-013）。"""

    GRADED = "graded"
    PENDING_REVIEW = "pending_review"


@dataclass(frozen=True)
class QuestionCounts:
    multi_choice: int
    short_answer: int
    scenario: int
    code_fill: int


@dataclass(frozen=True)
class VideoContent:
    """单个视频的领域内容（由 infrastructure 适配器从 mbz 接口转换而来）。"""

    video_id: str
    course_id: str
    chapter_id: str
    title: str
    sort: int
    duration_seconds: float
    course_document: str
    summary: str
    progress: float


@dataclass(frozen=True)
class Question:
    """领域题目。新生成时 question_id 为 None，入库后由仓储回填。"""

    question_id: str | None
    video_id: str | None
    type: QuestionType
    stem: str
    options: list[str]
    scenario: str | None
    code: str | None
    reference_answer: list[int] | list[str] | str
    explanation: str


@dataclass(frozen=True)
class GradeResult:
    """单题判分结果。PENDING_REVIEW 时 is_correct / score 必须为 None。"""

    question_id: str
    status: GradeStatus
    is_correct: bool | None
    score: float | None
    full_score: float
    feedback: str


@dataclass(frozen=True)
class DurationCheck:
    ok: bool
    selected_seconds: float
    lower_bound_seconds: float
    upper_bound_seconds: float
    message: str


@dataclass(frozen=True)
class PurchasedCourse:
    course_id: str
    title: str


@dataclass(frozen=True)
class PracticeSession:
    """一次自主练习或章节考试会话。course_id 非空（组员4 按此关联）。"""

    practice_id: str
    student_id: str
    course_id: str
    course_title: str
    chapter_id: str | None
    video_ids: list[str]
    session_type: str
    status: str
    started_at: datetime
    submitted_at: datetime | None
    total_score: float | None
    full_score: float | None
    pending_review_count: int


@dataclass(frozen=True)
class GradedAnswer:
    question_id: str
    answer: list[int] | list[str] | str
    result: GradeResult


@dataclass(frozen=True)
class PracticeSummary:
    practice_id: str
    session_type: str
    course_title: str
    status: str
    started_at: datetime
    submitted_at: datetime | None
    total_score: float | None
    full_score: float | None
    pending_review_count: int
