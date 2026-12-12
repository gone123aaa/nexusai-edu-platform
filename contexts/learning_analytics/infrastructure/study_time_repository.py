"""`study_time_daily` 的 SQLAlchemy 读写仓储（D-36）。

只负责持久化视频学习秒数；统计口径（归日、上限、封顶）来自 domain 纯函数。
同一学员同一天只有一行，写入采用「乐观更新 + 唯一键冲突重试」，
避免双标签页并发首插时返回 50000。
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import date
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contexts.learning_analytics.domain.study_time import clamp_heartbeat_seconds
from shared.infrastructure.db.models.analytics import StudyTimeDaily

_logger = logging.getLogger(__name__)

# 并发首插 / 乐观更新冲突时的最大重试次数。
_MAX_UPSERT_ATTEMPTS = 3


class SqlAlchemyStudyTimeStore:
    """`StudyTimeStore` 的 SQLAlchemy 实现。"""

    def __init__(self, session: Session) -> None:
        """保存数据库会话。

        Args:
            session: SQLAlchemy 会话，由调用方管理生命周期；写操作在此提交。
        """
        self._session = session

    def get_video_seconds(self, student_id: str, stat_date: date) -> int:
        """读取某学员某日的视频学习秒数；无记录返回 0。"""
        seconds = self._session.execute(
            select(StudyTimeDaily.video_seconds).where(
                StudyTimeDaily.student_id == student_id,
                StudyTimeDaily.stat_date == stat_date,
            )
        ).scalar_one_or_none()
        return max(0, int(seconds or 0))

    def get_video_seconds_by_date(
        self, student_id: str, start_date: date, end_date: date
    ) -> Mapping[date, int]:
        """读取日期区间（含两端）内的视频学习秒数。"""
        rows = self._session.execute(
            select(StudyTimeDaily.stat_date, StudyTimeDaily.video_seconds).where(
                StudyTimeDaily.student_id == student_id,
                StudyTimeDaily.stat_date >= start_date,
                StudyTimeDaily.stat_date <= end_date,
            )
        ).all()
        return {row.stat_date: max(0, int(row.video_seconds or 0)) for row in rows}

    def add_video_seconds(
        self, student_id: str, stat_date: date, seconds: int, cap: int
    ) -> tuple[int, int]:
        """原子累加某日视频学习秒数，返回 `(实际计入, 当日总数)`。

        Args:
            student_id: 学员 id。
            stat_date: 中国时区自然日。
            seconds: 本次希望累加的秒数。
            cap: 当日上限（今日已过秒数）。

        Returns:
            实际计入秒数与累加后的当日总数。

        实现要点：
        - 更新语句带 `WHERE video_seconds = 读取值`，并发下 rowcount 为 0 时重试；
        - 首插撞唯一键（另一标签页已插入）时回滚，重试走更新路径；
        - 每次计入前都用 domain 的 `clamp_heartbeat_seconds` 按当日上限截断。
        """
        requested = max(0, int(seconds))
        daily_cap = max(0, int(cap))
        if requested == 0:
            return 0, self.get_video_seconds(student_id, stat_date)

        for _ in range(_MAX_UPSERT_ATTEMPTS):
            row = self._session.execute(
                select(StudyTimeDaily.id, StudyTimeDaily.video_seconds).where(
                    StudyTimeDaily.student_id == student_id,
                    StudyTimeDaily.stat_date == stat_date,
                )
            ).one_or_none()

            if row is None:
                total = clamp_heartbeat_seconds(requested, 0, daily_cap)
                if total <= 0:
                    return 0, 0
                self._session.add(
                    StudyTimeDaily(
                        id=str(uuid4()),
                        student_id=student_id,
                        stat_date=stat_date,
                        video_seconds=total,
                    )
                )
                try:
                    self._session.commit()
                except IntegrityError:
                    # 另一请求已插入同一 (student_id, stat_date)，回滚后改走更新。
                    self._session.rollback()
                    continue
                return total, total

            current = max(0, int(row.video_seconds or 0))
            accepted = clamp_heartbeat_seconds(requested, current, daily_cap)
            if accepted <= 0:
                return 0, current

            result = self._session.execute(
                update(StudyTimeDaily)
                .where(
                    StudyTimeDaily.id == row.id,
                    StudyTimeDaily.video_seconds == current,
                )
                .values(video_seconds=current + accepted)
            )
            if result.rowcount == 1:
                self._session.commit()
                return accepted, current + accepted
            # 读取后、更新前被其他请求改写：回滚重试。
            self._session.rollback()

        current = self.get_video_seconds(student_id, stat_date)
        _logger.warning(
            "学习心跳并发冲突重试后仍未写入：student_id=%s, stat_date=%s",
            student_id,
            stat_date,
        )
        return 0, current
