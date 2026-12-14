"""learning_analytics 装配点：把 infrastructure 实现注入应用服务。

`interface` 是唯一允许同时导入 application 与本上下文 infrastructure 的层；
domain / application 只依赖端口，测试可用 Fake 替换。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Header

from contexts.learning_analytics.application.analytics_service import AnalyticsService
from contexts.learning_analytics.application.study_time_service import StudyTimeService
from contexts.learning_analytics.infrastructure.attribution_adapter import (
    LlmAttributionAdapter,
)
from contexts.learning_analytics.infrastructure.mbz_adapter import MbzStudyProgressAdapter
from contexts.learning_analytics.infrastructure.repositories import (
    SqlAlchemyLocalVideoProgressReader,
    SqlAlchemyPracticeRecordReader,
)
from contexts.learning_analytics.infrastructure.study_time_repository import (
    SqlAlchemyStudyTimeStore,
)
from shared.common.exception.base import InternalError, MbzTokenExpiredError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import Session, get_session
from shared.infrastructure.external.mbz_client import MbzClient
from shared.infrastructure.external.mbz_identity import StudentIdentity, current_student
from shared.infrastructure.llm.factory import get_llm

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_session)]
IdentityDep = Annotated[StudentIdentity, Depends(current_student)]

# interface 的上一级目录才是上下文根目录。
_PROMPT_PATH = (
    Path(__file__).resolve().parents[1] / "infrastructure" / "prompts" / "weak_point_attribution.md"
)


@dataclass(frozen=True)
class AnalyticsActor:
    """当前学员身份 + 仅用于外部课程系统的原始 token。"""

    token: str
    student_id: str


def current_analytics_actor(
    identity: IdentityDep,
    x_mbz_token: Annotated[str | None, Header(alias="X-Mbz-Token")] = None,
) -> AnalyticsActor:
    """解析当前学员，并保留原始 token 供 mbz 适配器使用。

    Raises:
        MbzTokenExpiredError: 缺少 `X-Mbz-Token`（映射为 40101）。
    """
    token = (x_mbz_token or "").strip()
    if not token:
        raise MbzTokenExpiredError("缺少学员登录凭证")
    return AnalyticsActor(token=token, student_id=identity.student_id)


ActorDep = Annotated[AnalyticsActor, Depends(current_analytics_actor)]


def get_study_progress(settings: SettingsDep) -> MbzStudyProgressAdapter:
    """学习进度端口：mbz 已购课程与视频列表。"""
    return MbzStudyProgressAdapter(MbzClient.from_settings(settings))


def get_record_reader(session: SessionDep) -> SqlAlchemyPracticeRecordReader:
    """练习记录只读端口：基于当前请求的 SQLAlchemy Session。"""
    return SqlAlchemyPracticeRecordReader(session)


def get_local_video_progress(session: SessionDep) -> SqlAlchemyLocalVideoProgressReader:
    """站内视频最高播放进度只读端口：基于当前请求的 SQLAlchemy Session。"""
    return SqlAlchemyLocalVideoProgressReader(session)


@lru_cache(maxsize=1)
def load_attribution_prompt() -> str:
    """读取薄弱点归因提示词，进程内只读一次。

    Raises:
        InternalError: 提示词文件缺失（部署错误，返回 50000）。
    """
    if not _PROMPT_PATH.is_file():
        raise InternalError("学情归因提示词缺失")
    return _PROMPT_PATH.read_text(encoding="utf-8")


def get_attribution(settings: SettingsDep) -> LlmAttributionAdapter:
    """归因端口：按配置选择真实 LLM 或 Fake。"""
    return LlmAttributionAdapter(get_llm(settings), load_attribution_prompt())


def get_analytics_service(
    settings: SettingsDep,
    study_progress: Annotated[MbzStudyProgressAdapter, Depends(get_study_progress)],
    record_reader: Annotated[SqlAlchemyPracticeRecordReader, Depends(get_record_reader)],
    attribution: Annotated[LlmAttributionAdapter, Depends(get_attribution)],
    local_video_progress: Annotated[
        SqlAlchemyLocalVideoProgressReader | None, Depends(get_local_video_progress)
    ] = None,
) -> AnalyticsService:
    """组装学情总览用例，阈值从配置读取（默认 80.0，0–100 刻度）。"""
    return AnalyticsService(
        study_progress=study_progress,
        record_reader=record_reader,
        attribution=attribution,
        progress_threshold=settings.video_completed_progress_threshold,
        local_video_progress=local_video_progress,
    )


ServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]


def get_study_time_store(session: SessionDep) -> SqlAlchemyStudyTimeStore:
    """视频学习秒数端口：基于当前请求的 SQLAlchemy Session。"""
    return SqlAlchemyStudyTimeStore(session)


def get_study_time_service(
    study_time_store: Annotated[SqlAlchemyStudyTimeStore, Depends(get_study_time_store)],
    record_reader: Annotated[SqlAlchemyPracticeRecordReader, Depends(get_record_reader)],
) -> StudyTimeService:
    """组装学习时长用例（心跳上报 + 汇总）。"""
    return StudyTimeService(study_time_store=study_time_store, record_reader=record_reader)


StudyTimeServiceDep = Annotated[StudyTimeService, Depends(get_study_time_service)]
