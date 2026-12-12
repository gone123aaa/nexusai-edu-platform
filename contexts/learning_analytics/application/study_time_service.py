"""站内学习时长应用服务（D-36）。

用途：
1. 视频学习心跳：按中国时区归日，原子累加 `study_time_daily`，并受当日已过秒数约束；
2. 个人中心汇总：读取视频日聚合，实时汇总已提交练习/考试的作答时长，
   由 domain 纯函数计算今日 / 本周 / 本月 / 本季度四个区间。

本层不直接访问 HTTP / SQLAlchemy，全部通过端口调用，测试用 Fake 实现。
"""

from __future__ import annotations

from datetime import datetime

from contexts.learning_analytics.domain.models import (
    StudyHeartbeatResult,
    StudySummary,
    SubmittedSession,
)
from contexts.learning_analytics.domain.ports import PracticeRecordReader, StudyTimeStore
from contexts.learning_analytics.domain.rules import INCLUDED_SESSION_TYPES
from contexts.learning_analytics.domain.study_time import (
    MAX_HEARTBEAT_SECONDS,
    build_study_summary,
    elapsed_seconds_today,
    resolve_study_periods,
)


class StudyTimeService:
    """视频心跳与学习时长汇总的应用服务。"""

    def __init__(
        self, study_time_store: StudyTimeStore, record_reader: PracticeRecordReader
    ) -> None:
        """保存端口依赖。

        Args:
            study_time_store: 视频日聚合读写端口。
            record_reader: 已提交会话只读端口。
        """
        self._study_time_store = study_time_store
        self._record_reader = record_reader

    def record_heartbeat(
        self, student_id: str, seconds: int, now: datetime | None = None
    ) -> StudyHeartbeatResult:
        """记录一次视频学习心跳。

        Args:
            student_id: 学员 id。
            seconds: 客户端上报的有效播放秒数（0–60）。
            now: 当前时刻，供测试注入；缺省取系统 UTC 时间。

        Returns:
            实际计入秒数与当日视频总秒数。

        `seconds = 0` 是合法 no-op：不写库，只返回当前当日秒数（契约 §11.1）。
        非零值仍会再夹紧到 60 秒；当日上限由存储层以原子更新保证。
        """
        periods = resolve_study_periods(now)
        if seconds <= 0:
            return StudyHeartbeatResult(
                accepted_seconds=0,
                today_video_seconds=self._study_time_store.get_video_seconds(
                    student_id, periods.today_date
                ),
            )

        requested = min(int(seconds), MAX_HEARTBEAT_SECONDS)
        accepted, today_total = self._study_time_store.add_video_seconds(
            student_id,
            periods.today_date,
            requested,
            cap=elapsed_seconds_today(periods.now_utc),
        )
        return StudyHeartbeatResult(
            accepted_seconds=accepted,
            today_video_seconds=today_total,
        )

    def get_study_summary(self, student_id: str, now: datetime | None = None) -> StudySummary:
        """汇总学员今日 / 本周 / 本月 / 本季度学习时长。

        Args:
            student_id: 学员 id。
            now: 当前时刻，供测试注入；缺省取系统 UTC 时间。

        Returns:
            四个区间的学习秒数。

        练习/考试时长不落库：每次按提交时间区间实时读取会话，由 domain
        计算单次时长并归日（D-36），避免 `self_practice` 跨上下文写入。
        """
        periods = resolve_study_periods(now)
        video_seconds = self._study_time_store.get_video_seconds_by_date(
            student_id, periods.data_start_date, periods.today_date
        )
        sessions: list[SubmittedSession] = self._record_reader.list_submitted_sessions(
            student_id,
            INCLUDED_SESSION_TYPES,
            submitted_from=periods.start_utc(periods.data_start_date),
            submitted_to=periods.now_utc,
        )
        return build_study_summary(periods.now_utc, video_seconds, sessions)
