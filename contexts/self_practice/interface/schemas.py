"""self_practice REST schemas：JSON camelCase ↔ application DTO（D-24）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from contexts.self_practice.application.dtos import (
    AvailableVideosResult,
    DetailResult,
    FrontendQuestion,
    HistoryResult,
    ResultItem,
    StartResult,
    SubmitResult,
)
from shared.common.util.date_util import to_iso_utc


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class StartRequest(CamelModel):
    course_id: str = Field(min_length=1)
    video_ids: list[str] = Field(min_length=1)


class ChapterExamRequest(CamelModel):
    course_id: str = Field(min_length=1)
    chapter_id: str | None = None


class AnswerIn(CamelModel):
    question_id: str = Field(min_length=1)
    answer: list[int] | list[str] | str


class SubmitRequest(CamelModel):
    practice_id: str = Field(min_length=1)
    answers: list[AnswerIn] = Field(min_length=1)


class VideoOut(CamelModel):
    video_id: str
    title: str
    sort: int
    duration_seconds: float
    completed: bool


class AvailableVideosOut(CamelModel):
    course_title: str
    videos: list[VideoOut]

    @classmethod
    def from_dto(cls, dto: AvailableVideosResult) -> AvailableVideosOut:
        return cls(
            course_title=dto.course_title,
            videos=[VideoOut(**video.__dict__) for video in dto.videos],
        )


class QuestionOut(CamelModel):
    question_id: str | None
    video_id: str | None
    type: str
    stem: str
    options: list[str]
    scenario: str | None
    code: str | None

    @classmethod
    def from_dto(cls, dto: FrontendQuestion) -> QuestionOut:
        return cls(**dto.__dict__)


class StartOut(CamelModel):
    practice_id: str
    session_type: str
    total_duration_seconds: float
    questions: list[QuestionOut]
    warnings: list[str]

    @classmethod
    def from_dto(cls, dto: StartResult) -> StartOut:
        return cls(
            practice_id=dto.practice_id,
            session_type=dto.session_type,
            total_duration_seconds=dto.total_duration_seconds,
            questions=[QuestionOut.from_dto(question) for question in dto.questions],
            warnings=list(dto.warnings),
        )


class ResultOut(CamelModel):
    question_id: str | None
    type: str
    stem: str
    options: list[str]
    scenario: str | None
    code: str | None
    answer: list[int] | list[str] | str
    status: str
    is_correct: bool | None
    score: float | None
    full_score: float
    feedback: str
    reference_answer: list[int] | list[str] | str
    explanation: str

    @classmethod
    def from_dto(cls, dto: ResultItem) -> ResultOut:
        return cls(
            **{
                **dto.__dict__,
                "status": str(dto.status),
            }
        )


class SubmitOut(CamelModel):
    practice_id: str
    total_score: float
    full_score: float
    pending_review_count: int
    results: list[ResultOut]

    @classmethod
    def from_dto(cls, dto: SubmitResult) -> SubmitOut:
        return cls(
            practice_id=dto.practice_id,
            total_score=dto.total_score,
            full_score=dto.full_score,
            pending_review_count=dto.pending_review_count,
            results=[ResultOut.from_dto(item) for item in dto.results],
        )


class HistoryItemOut(CamelModel):
    practice_id: str
    session_type: str
    course_title: str
    started_at: str
    submitted_at: str | None
    total_score: float | None
    full_score: float | None
    status: str


class HistoryOut(CamelModel):
    sessions: list[HistoryItemOut]

    @classmethod
    def from_dto(cls, dto: HistoryResult) -> HistoryOut:
        return cls(
            sessions=[
                HistoryItemOut(
                    practice_id=item.practice_id,
                    session_type=item.session_type,
                    course_title=item.course_title,
                    started_at=_iso(item.started_at),
                    submitted_at=_iso(item.submitted_at),
                    total_score=item.total_score,
                    full_score=item.full_score,
                    status=item.status,
                )
                for item in dto.sessions
            ]
        )


class DetailOut(CamelModel):
    practice_id: str
    session_type: str
    course_title: str
    status: str
    started_at: str
    submitted_at: str | None
    total_score: float | None
    full_score: float | None
    pending_review_count: int
    results: list[ResultOut]

    @classmethod
    def from_dto(cls, dto: DetailResult) -> DetailOut:
        return cls(
            practice_id=dto.practice_id,
            session_type=dto.session_type,
            course_title=dto.course_title,
            status=dto.status,
            started_at=_iso(dto.started_at),
            submitted_at=_iso(dto.submitted_at),
            total_score=dto.total_score,
            full_score=dto.full_score,
            pending_review_count=dto.pending_review_count,
            results=[ResultOut.from_dto(item) for item in dto.results],
        )


def _iso(value: datetime | None) -> str:
    return to_iso_utc(value) if value is not None else ""


def answer_items(body: SubmitRequest) -> list[dict[str, Any]]:
    """把请求 DTO 转为 application.submit 期望的最小结构。"""
    return [{"questionId": item.question_id, "answer": item.answer} for item in body.answers]
