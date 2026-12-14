"""Student video playback progress (resume) and Bilibili-style danmaku endpoints."""

from __future__ import annotations

import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import asc, desc, select

from shared.common.exception.base import BadRequestError
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models.video import VideoDanmaku, VideoPlayProgress
from shared.infrastructure.db.session import Session, get_session
from shared.infrastructure.external.mbz_identity import (
    StudentIdentity,
    get_identity_resolver,
)
from shared.infrastructure.web.response import ok

router = APIRouter(prefix="/api/v1/video", tags=["video"])

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MAX_DANMAKU_RETURN = 1000


def get_student_identity(
    x_mbz_token: Annotated[str | None, Header(alias="X-Mbz-Token")] = None,
) -> StudentIdentity:
    return get_identity_resolver().resolve(x_mbz_token)


StudentDep = Annotated[StudentIdentity, Depends(get_student_identity)]
SessionDep = Annotated[Session, Depends(get_session)]


class VideoProgressSaveRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    course_id: str = Field(alias="courseId", min_length=1, max_length=64)
    video_id: str = Field(alias="videoId", min_length=1, max_length=64)
    position_seconds: float = Field(alias="positionSeconds", ge=0.0, le=86400.0)
    duration_seconds: float = Field(default=0.0, alias="durationSeconds", ge=0.0, le=86400.0)
    completed: bool = Field(default=False)

    @field_validator("course_id", "video_id")
    @classmethod
    def strip_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("不能为空")
        return cleaned


class DanmakuCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    course_id: str = Field(alias="courseId", min_length=1, max_length=64)
    video_id: str = Field(alias="videoId", min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=100)
    time_seconds: float = Field(alias="timeSeconds", ge=0.0, le=86400.0)
    color: str = Field(default="#FFFFFF")
    mode: Literal["scroll", "top", "bottom"] = Field(default="scroll")

    @field_validator("course_id", "video_id")
    @classmethod
    def strip_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("不能为空")
        return cleaned

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("弹幕内容不能为空")
        if len(cleaned) > 100:
            raise ValueError("弹幕内容不能超过 100 字")
        return cleaned

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not _HEX_COLOR_RE.match(cleaned):
            raise ValueError("颜色格式必须为 #RRGGBB")
        return cleaned


def _compute_progress_pct(
    position_seconds: float, duration_seconds: float, *, completed: bool = False
) -> float:
    if completed:
        return 100.0
    if duration_seconds <= 0 or position_seconds <= 0:
        return 0.0
    return round(min(100.0, max(0.0, (position_seconds / duration_seconds) * 100.0)), 2)


def _serialize_progress(row: VideoPlayProgress) -> dict:
    return {
        "courseId": row.course_id,
        "videoId": row.video_id,
        "positionSeconds": round(float(row.position_seconds), 2),
        "durationSeconds": round(float(row.duration_seconds), 2),
        "maxProgress": round(float(row.max_progress or 0.0), 2),
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _serialize_danmaku(row: VideoDanmaku) -> dict:
    return {
        "id": row.id,
        "courseId": row.course_id,
        "videoId": row.video_id,
        "studentId": row.student_id,
        "senderNickname": row.sender_nickname,
        "content": row.content,
        "timeSeconds": round(float(row.time_seconds), 2),
        "color": row.color,
        "mode": row.mode,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/progress")
def get_course_progress(
    course_id: Annotated[str, Query(alias="courseId", min_length=1, max_length=64)],
    student: StudentDep,
    session: SessionDep,
) -> dict:
    cleaned_course = course_id.strip()
    if not cleaned_course:
        raise BadRequestError("courseId 不能为空")
    rows = (
        session.execute(
            select(VideoPlayProgress)
            .where(
                VideoPlayProgress.student_id == student.student_id,
                VideoPlayProgress.course_id == cleaned_course,
            )
            .order_by(desc(VideoPlayProgress.updated_at))
        )
        .scalars()
        .all()
    )
    items = [_serialize_progress(row) for row in rows]
    return ok(
        {
            "courseId": cleaned_course,
            "lastVideoId": items[0]["videoId"] if items else None,
            "items": items,
        }
    )


@router.put("/progress")
def save_video_progress(
    body: VideoProgressSaveRequest,
    student: StudentDep,
    session: SessionDep,
) -> dict:
    existing = session.execute(
        select(VideoPlayProgress).where(
            VideoPlayProgress.student_id == student.student_id,
            VideoPlayProgress.video_id == body.video_id,
        )
    ).scalar_one_or_none()
    now = utcnow()
    if existing is None:
        initial_max = _compute_progress_pct(
            body.position_seconds,
            body.duration_seconds,
            completed=body.completed,
        )
        existing = VideoPlayProgress(
            id=str(uuid.uuid4()),
            student_id=student.student_id,
            course_id=body.course_id,
            video_id=body.video_id,
            position_seconds=body.position_seconds,
            duration_seconds=body.duration_seconds,
            max_progress=initial_max,
            updated_at=now,
        )
        session.add(existing)
    else:
        existing.course_id = body.course_id
        existing.position_seconds = body.position_seconds
        if body.duration_seconds > 0:
            existing.duration_seconds = body.duration_seconds
        effective_duration = float(existing.duration_seconds or 0.0)
        current_pct = _compute_progress_pct(
            body.position_seconds,
            effective_duration,
            completed=body.completed,
        )
        existing.max_progress = max(float(existing.max_progress or 0.0), current_pct)
        existing.updated_at = now
    session.commit()
    session.refresh(existing)
    return ok(_serialize_progress(existing))


@router.get("/danmaku")
def list_video_danmaku(
    video_id: Annotated[str, Query(alias="videoId", min_length=1, max_length=64)],
    _student: StudentDep,
    session: SessionDep,
) -> dict:
    cleaned_video = video_id.strip()
    if not cleaned_video:
        raise BadRequestError("videoId 不能为空")
    rows = (
        session.execute(
            select(VideoDanmaku)
            .where(VideoDanmaku.video_id == cleaned_video)
            .order_by(asc(VideoDanmaku.time_seconds), asc(VideoDanmaku.created_at))
            .limit(_MAX_DANMAKU_RETURN)
        )
        .scalars()
        .all()
    )
    items = [_serialize_danmaku(row) for row in rows]
    return ok(
        {
            "videoId": cleaned_video,
            "total": len(items),
            "items": items,
        }
    )


@router.post("/danmaku")
def create_video_danmaku(
    body: DanmakuCreateRequest,
    student: StudentDep,
    session: SessionDep,
) -> dict:
    row = VideoDanmaku(
        id=str(uuid.uuid4()),
        course_id=body.course_id,
        video_id=body.video_id,
        student_id=student.student_id,
        sender_nickname=(student.nickname or "学员")[:64],
        content=body.content,
        time_seconds=body.time_seconds,
        color=body.color,
        mode=body.mode,
        created_at=utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return ok(_serialize_danmaku(row))
