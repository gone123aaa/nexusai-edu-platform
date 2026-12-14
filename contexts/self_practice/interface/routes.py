"""self_practice REST 路由：6 个用例，统一 ok() 响应（FR-011~FR-037）。"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from contexts.self_practice.interface.dependencies import ActorDep, ServiceDep
from contexts.self_practice.interface.schemas import (
    AvailableVideosOut,
    ChapterExamRequest,
    DetailOut,
    HistoryOut,
    StartOut,
    StartRequest,
    SubmitOut,
    SubmitRequest,
    answer_items,
)
from shared.infrastructure.web.response import ok

router = APIRouter(prefix="/api/v1/practice", tags=["practice"])


@router.get("/available-videos")
def available_videos(
    course_id: Annotated[str, Query(alias="courseId", min_length=1)],
    actor: ActorDep,
    service: ServiceDep,
) -> dict:
    result = service.available_videos(actor.token, course_id, student_id=actor.student_id)
    return ok(AvailableVideosOut.from_dto(result).model_dump(by_alias=True))


@router.post("/start")
def start(body: StartRequest, actor: ActorDep, service: ServiceDep) -> dict:
    result = service.start(actor.token, actor.student_id, body.course_id, body.video_ids)
    return ok(StartOut.from_dto(result).model_dump(by_alias=True))


@router.post("/chapter-exam")
def chapter_exam(body: ChapterExamRequest, actor: ActorDep, service: ServiceDep) -> dict:
    result = service.chapter_exam(actor.token, actor.student_id, body.course_id, body.chapter_id)
    return ok(StartOut.from_dto(result).model_dump(by_alias=True))


@router.post("/submit")
def submit(body: SubmitRequest, actor: ActorDep, service: ServiceDep) -> dict:
    result = service.submit(actor.token, actor.student_id, body.practice_id, answer_items(body))
    return ok(SubmitOut.from_dto(result).model_dump(by_alias=True))


@router.get("/history")
def history(
    actor: ActorDep,
    service: ServiceDep,
    session_type: Annotated[
        Literal["practice", "chapter_exam"] | None, Query(alias="sessionType")
    ] = None,
) -> dict:
    result = service.history(actor.student_id, session_type)
    return ok(HistoryOut.from_dto(result).model_dump(by_alias=True))


@router.get("/{practice_id}")
def detail(practice_id: str, actor: ActorDep, service: ServiceDep) -> dict:
    result = service.detail(actor.token, actor.student_id, practice_id)
    return ok(DetailOut.from_dto(result).model_dump(by_alias=True))
