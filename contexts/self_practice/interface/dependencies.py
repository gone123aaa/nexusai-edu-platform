"""self_practice 唯一装配点（D-23）。

只在本文件内把两个生产者 infrastructure 装配进 PracticeService；
domain / application / self_practice.infrastructure 均不导入生产者。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header

from contexts.exam_grading.infrastructure.adapter import GradingAdapter
from contexts.exam_paper_generation.infrastructure.adapter import QuestionGenerationAdapter
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.infrastructure.mbz_adapter import (
    MbzPurchasedCourseAdapter,
    MbzVideoContentAdapter,
)
from contexts.self_practice.infrastructure.qwen_llm import (
    ali_key_from_env,
    build_qwen_llm,
)
from contexts.self_practice.infrastructure.repository import SqlPracticeRepository
from shared.common.exception.base import MbzTokenExpiredError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import Session, get_session
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.external.mbz_identity import StudentIdentity, current_student
from shared.infrastructure.llm.factory import get_llm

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


def _llm_for(settings: Settings) -> Any:
    """选择 LLM：系统变量 ALI_KEY 存在时用千问 flash，否则沿用 shared 装配。

    读取 ALI_KEY 的入口收敛在 qwen_llm.ali_key_from_env；默认（无 ALI_KEY）时
    行为与改动前完全一致（get_llm 按 LLM_PROVIDER=fake/deepseek 装配），
    因此自动化测试与未配置千问的开发环境不受影响。
    """
    if ali_key_from_env():
        return build_qwen_llm(timeout_seconds=settings.llm_timeout_seconds)
    return get_llm(settings)


def get_generation_port(settings: SettingsDep) -> QuestionGenerationAdapter:
    return QuestionGenerationAdapter(_llm_for(settings))


def get_grading_port(settings: SettingsDep) -> GradingAdapter:
    return GradingAdapter(_llm_for(settings))


def get_practice_service(
    settings: SettingsDep,
    videos: Annotated[MbzVideoContentAdapter, Depends(get_video_content_port)],
    courses: Annotated[MbzPurchasedCourseAdapter, Depends(get_purchased_course_port)],
    generation: Annotated[QuestionGenerationAdapter, Depends(get_generation_port)],
    grading: Annotated[GradingAdapter, Depends(get_grading_port)],
    repository: Annotated[SqlPracticeRepository, Depends(get_repository)],
) -> PracticeService:
    return PracticeService(
        video_content=videos,
        purchased_course=courses,
        generation=generation,
        grading=grading,
        repository=repository,
        min_minutes=settings.practice_min_minutes,
        max_minutes=settings.practice_max_minutes,
        practice_daily_limit=settings.practice_daily_limit,
        exam_daily_limit=settings.exam_daily_limit,
        progress_threshold=settings.video_completed_progress_threshold,
    )


ServiceDep = Annotated[PracticeService, Depends(get_practice_service)]
