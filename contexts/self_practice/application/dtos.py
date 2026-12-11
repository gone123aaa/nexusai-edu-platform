"""self_practice 应用服务返回 DTO。

这些 DTO 是 application 与 interface 之间的边界对象：application 返回领域/半结构化
数据，interface 负责转成 camelCase JSON（D-24）。DTO 用普通 dataclass，不依赖
Pydantic / FastAPI，保持 application 层无框架依赖。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from contexts.self_practice.domain.ports import GradeStatus, Question, QuestionType


@dataclass(frozen=True)
class VideoListItem:
    """available-videos 单条。"""

    video_id: str
    title: str
    sort: int
    duration_seconds: float
    completed: bool


@dataclass(frozen=True)
class AvailableVideosResult:
    course_title: str
    videos: list[VideoListItem]


@dataclass(frozen=True)
class FrontendQuestion:
    """发起练习/考试时返回给前端的题目（不含答案与解析）。"""

    question_id: str | None
    video_id: str | None
    type: str  # D-13 前端枚举：indefinite / essay / scenario / code
    stem: str
    options: list[str]
    scenario: str | None
    code: str | None


@dataclass(frozen=True)
class StartResult:
    practice_id: str
    session_type: str
    total_duration_seconds: float
    questions: list[FrontendQuestion]
    warnings: list[str]


@dataclass(frozen=True)
class ResultItem:
    """提交判分 / 回顾的单题结果（含答案、判分与解析）。"""

    question_id: str | None
    type: str
    stem: str
    options: list[str]
    scenario: str | None
    code: str | None
    answer: list[int] | list[str] | str
    status: GradeStatus
    is_correct: bool | None
    score: float | None
    full_score: float
    feedback: str
    reference_answer: list[int] | list[str] | str
    explanation: str


@dataclass(frozen=True)
class SubmitResult:
    practice_id: str
    total_score: float
    full_score: float
    pending_review_count: int
    results: list[ResultItem]


@dataclass(frozen=True)
class HistoryItem:
    practice_id: str
    session_type: str
    course_title: str
    started_at: datetime
    submitted_at: datetime | None
    total_score: float | None
    full_score: float | None
    status: str


@dataclass(frozen=True)
class HistoryResult:
    sessions: list[HistoryItem]


@dataclass(frozen=True)
class DetailResult:
    practice_id: str
    session_type: str
    course_title: str
    status: str
    started_at: datetime
    submitted_at: datetime | None
    total_score: float | None
    full_score: float | None
    pending_review_count: int
    results: list[ResultItem]


def to_frontend_question_dto(question: Question) -> FrontendQuestion:
    """把领域题目转为不含答案的前端 DTO（题型映射 D-13）。"""
    from contexts.self_practice.domain.rules import to_frontend_question

    raw = to_frontend_question(question)
    return FrontendQuestion(
        question_id=raw["question_id"],
        video_id=raw["video_id"],
        type=raw["type"],
        stem=raw["stem"],
        options=raw["options"],
        scenario=raw["scenario"],
        code=raw["code"],
    )


def frontend_type(qtype: QuestionType) -> str:
    """题型 → 前端枚举字符串（供 ResultItem 组装）。"""
    from contexts.self_practice.domain.models import to_frontend_question_type

    return to_frontend_question_type(qtype)
