"""self_practice 唯一装配点（D-23）。

只在本文件内把两个生产者 infrastructure 装配进 PracticeService；
domain / application / self_practice.infrastructure 均不导入生产者。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header

from contexts.exam_grading.infrastructure.adapter import GradingAdapter
from contexts.exam_paper_generation.infrastructure.adapter import QuestionGenerationAdapter
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.infrastructure.mbz_adapter import (
    MbzPurchasedCourseAdapter,
    MbzVideoContentAdapter,
)
from contexts.self_practice.infrastructure.repository import (
    SqlLocalVideoProgressReader,
    SqlPracticeRepository,
)
from shared.common.exception.base import MbzTokenExpiredError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import Session, get_session
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.external.mbz_identity import StudentIdentity, current_student
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.memory.in_memory import InMemoryStore
from shared.infrastructure.memory.redis_store import RedisMemoryStore, create_memory_store

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_session)]
IdentityDep = Annotated[StudentIdentity, Depends(current_student)]


@dataclass(frozen=True)
class PracticeActor:
    """当前学员身份 + 仅用于外部课程系统的原始 token。"""

    token: str
    student_id: str


def current_practice_actor(
    identity: IdentityDep,
    x_mbz_token: Annotated[str | None, Header(alias="X-Mbz-Token")] = None,
) -> PracticeActor:
    token = (x_mbz_token or "").strip()
    if not token:
        raise MbzTokenExpiredError("缺少学员登录凭证")
    return PracticeActor(token=token, student_id=identity.student_id)


ActorDep = Annotated[PracticeActor, Depends(current_practice_actor)]


def get_video_content_port(settings: SettingsDep) -> MbzVideoContentAdapter:
    return MbzVideoContentAdapter(MbzClient.from_settings(settings))


def get_purchased_course_port(settings: SettingsDep) -> MbzPurchasedCourseAdapter:
    return MbzPurchasedCourseAdapter(MbzClient.from_settings(settings))


def get_repository(session: SessionDep) -> SqlPracticeRepository:
    return SqlPracticeRepository(session)


def get_local_video_progress_port(session: SessionDep) -> SqlLocalVideoProgressReader:
    return SqlLocalVideoProgressReader(session)


def get_generation_port(settings: SettingsDep) -> QuestionGenerationAdapter:
    return QuestionGenerationAdapter(get_llm(settings))


def get_grading_port(settings: SettingsDep) -> GradingAdapter:
    return GradingAdapter(get_llm(settings))


@lru_cache(maxsize=1)
def _get_generation_lock() -> InMemoryStore | RedisMemoryStore:
    """进程内单例锁存储：开发/测试用内存，生产用 Redis 7（D-34）。"""
    store = create_memory_store()
    assert isinstance(store, (InMemoryStore, RedisMemoryStore))
    return store


def get_practice_service(
    settings: SettingsDep,
    videos: Annotated[MbzVideoContentAdapter, Depends(get_video_content_port)],
    courses: Annotated[MbzPurchasedCourseAdapter, Depends(get_purchased_course_port)],
    generation: Annotated[QuestionGenerationAdapter, Depends(get_generation_port)],
    grading: Annotated[GradingAdapter, Depends(get_grading_port)],
    repository: Annotated[SqlPracticeRepository, Depends(get_repository)],
    local_video_progress: Annotated[
        SqlLocalVideoProgressReader, Depends(get_local_video_progress_port)
    ],
) -> PracticeService:
    return PracticeService(
        video_content=videos,
        purchased_course=courses,
        generation=generation,
        grading=grading,
        repository=repository,
        local_video_progress=local_video_progress,
        generation_lock=_get_generation_lock(),
        generation_lock_ttl_seconds=max(120, settings.generation_timeout_seconds),
        min_minutes=settings.practice_min_minutes,
        max_minutes=settings.practice_max_minutes,
        practice_daily_limit=settings.practice_daily_limit,
        exam_daily_limit=settings.exam_daily_limit,
        progress_threshold=settings.video_completed_progress_threshold,
    )


ServiceDep = Annotated[PracticeService, Depends(get_practice_service)]
