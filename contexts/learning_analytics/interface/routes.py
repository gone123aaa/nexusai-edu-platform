"""学情 REST 路由：学员学情总览（FR-022、FR-023、FR-024、FR-038）与学习时长（D-36）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path

from contexts.learning_analytics.interface.dependencies import (
    ActorDep,
    ServiceDep,
    StudyTimeServiceDep,
)
from contexts.learning_analytics.interface.schemas import (
    AnalyticsOverviewOut,
    StudyHeartbeatIn,
    StudyHeartbeatOut,
    StudySummaryOut,
)
from shared.infrastructure.web.response import ok

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])

# 外部 id 实际约 19–20 位；限制长度用于拒绝明显非法的路径参数（契约 §6 → 40000）。
_STUDENT_ID_MAX_LENGTH = 64


@router.get("/student/{student_id}")
def student_overview(
    student_id: Annotated[str, Path(min_length=1, max_length=_STUDENT_ID_MAX_LENGTH)],
    actor: ActorDep,
    service: ServiceDep,
) -> dict:
    """查询指定学员的学情总览。

    路径 `studentId` 必须等于当前登录学员，否则应用服务抛 `ForbiddenError`（40300）。
    mbz 失败直接返回 50002；LLM 归因失败在应用层逐项兜底，不会让接口失败。
    """
    result = service.get_student_overview(student_id, actor.student_id, actor.token)
    return ok(AnalyticsOverviewOut.from_dto(result).model_dump(by_alias=True))


@router.post("/study-time/heartbeat")
def report_study_heartbeat(
    payload: StudyHeartbeatIn,
    actor: ActorDep,
    service: StudyTimeServiceDep,
) -> dict:
    """上报一次视频有效播放心跳（契约 §11.1）。

    `seconds = 0` 是合法 no-op；超过当日已过秒数的部分会被截断，
    响应中的 `acceptedSeconds` 是实际计入值。
    """
    result = service.record_heartbeat(actor.student_id, payload.seconds)
    return ok(StudyHeartbeatOut.from_dto(result).model_dump(by_alias=True))


@router.get("/study-summary")
def study_summary(actor: ActorDep, service: StudyTimeServiceDep) -> dict:
    """查询当前学员今日 / 本周 / 本月 / 本季度学习时长（契约 §11.2）。"""
    result = service.get_study_summary(actor.student_id)
    return ok(StudySummaryOut.from_dto(result).model_dump(by_alias=True))
