"""`StudyTimeService` 编排测试（Fake 端口，D-36）。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime

from contexts.learning_analytics.application.study_time_service import StudyTimeService
from contexts.learning_analytics.domain.models import SubmittedSession
from contexts.learning_analytics.domain.rules import INCLUDED_SESSION_TYPES

NOW = datetime(2026, 12, 13, 4, 30, tzinfo=UTC)  # 中国时区 12-13 12:30


class FakeStudyTimeStore:
    def __init__(self) -> None:
        self.daily: dict[date, int] = {}
        self.add_calls: list[tuple[str, date, int, int]] = []
        self.range_calls: list[tuple[str, date, date]] = []

    def get_video_seconds(self, student_id: str, stat_date: date) -> int:
        return self.daily.get(stat_date, 0)

    def get_video_seconds_by_date(
        self, student_id: str, start_date: date, end_date: date
    ) -> Mapping[date, int]:
        self.range_calls.append((student_id, start_date, end_date))
        return {
            day: seconds for day, seconds in self.daily.items() if start_date <= day <= end_date
        }

    def add_video_seconds(
        self, student_id: str, stat_date: date, seconds: int, cap: int
    ) -> tuple[int, int]:
        self.add_calls.append((student_id, stat_date, seconds, cap))
        current = self.daily.get(stat_date, 0)
        accepted = max(0, min(seconds, 60, cap - current))
        self.daily[stat_date] = current + accepted
        return accepted, self.daily[stat_date]


class FakeRecordReader:
    def __init__(self) -> None:
        self.sessions: list[SubmittedSession] = []
        self.session_calls: list[tuple[str, Sequence[str], datetime, datetime | None]] = []

    def list_submitted_answers(self, student_id, session_types):  # pragma: no cover
        raise AssertionError("学习时长汇总不应读取逐题作答")

    def list_submitted_sessions(
        self,
        student_id: str,
        session_types: Sequence[str],
        submitted_from: datetime,
        submitted_to: datetime | None = None,
    ) -> list[SubmittedSession]:
        self.session_calls.append((student_id, session_types, submitted_from, submitted_to))
        return self.sessions


def build_service() -> tuple[StudyTimeService, FakeStudyTimeStore, FakeRecordReader]:
    store = FakeStudyTimeStore()
    reader = FakeRecordReader()
    return StudyTimeService(store, reader), store, reader


class TestHeartbeat:
    def test_zero_seconds_is_noop_and_returns_current_total(self):
        service, store, _ = build_service()
        store.daily[date(2026, 12, 13)] = 120

        result = service.record_heartbeat("s1", 0, now=NOW)

        assert result.accepted_seconds == 0
        assert result.today_video_seconds == 120
        assert store.add_calls == []

    def test_positive_seconds_are_capped_at_sixty_and_elapsed_today(self):
        service, store, _ = build_service()

        result = service.record_heartbeat("s1", 90, now=NOW)

        # 12:30 -> 今日已过 45000 秒；单次上限 60 秒。
        assert store.add_calls == [("s1", date(2026, 12, 13), 60, 45000)]
        assert result.accepted_seconds == 60
        assert result.today_video_seconds == 60

    def test_store_reports_actual_accepted_seconds(self):
        service, store, _ = build_service()
        # 上限只剩余 5 秒。
        store.daily[date(2026, 12, 13)] = 44995

        result = service.record_heartbeat("s1", 15, now=NOW)

        assert result.accepted_seconds == 5
        assert result.today_video_seconds == 45000


class TestSummary:
    def test_reads_video_days_and_submitted_sessions_then_builds_summary(self):
        service, store, reader = build_service()
        store.daily = {
            date(2026, 12, 13): 600,
            date(2026, 12, 12): 1800,
            date(2026, 9, 1): 999,
        }
        reader.sessions = [
            SubmittedSession(
                session_id="p1",
                started_at=datetime(2026, 12, 13, 3, 0, tzinfo=UTC),
                submitted_at=datetime(2026, 12, 13, 3, 10, tzinfo=UTC),
            )
        ]

        summary = service.get_study_summary("s1", now=NOW)

        # data_start = 季度首日 2026-10-01（本周一 12-07 晚于季度首日）。
        assert store.range_calls == [("s1", date(2026, 10, 1), date(2026, 12, 13))]
        assert reader.session_calls == [
            (
                "s1",
                INCLUDED_SESSION_TYPES,
                datetime(2026, 9, 30, 16, 0, tzinfo=UTC),
                NOW,
            )
        ]
        assert summary.today_seconds == 1200
        assert summary.week_seconds == 1800 + 1200
        assert summary.month_seconds == 1800 + 1200
        assert summary.quarter_seconds == 1800 + 1200

    def test_no_data_returns_zeros(self):
        service, _, _ = build_service()

        summary = service.get_study_summary("s1", now=NOW)

        assert summary.today_seconds == 0
        assert summary.week_seconds == 0
        assert summary.month_seconds == 0
        assert summary.quarter_seconds == 0
