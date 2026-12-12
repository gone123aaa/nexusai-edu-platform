"""站内学习时长 domain 纯函数单测（D-36）。"""

from __future__ import annotations

from datetime import UTC, date, datetime

from contexts.learning_analytics.domain.models import SubmittedSession
from contexts.learning_analytics.domain.study_time import (
    MAX_DAILY_SECONDS,
    MAX_SESSION_SECONDS,
    build_study_summary,
    china_midnight_utc,
    clamp_heartbeat_seconds,
    elapsed_seconds_today,
    resolve_study_periods,
    session_seconds,
)


class TestResolvePeriods:
    def test_uses_china_timezone_for_day_and_week_boundaries(self):
        # UTC 2026-12-12 16:30 = 中国时区 12-13 00:30（周日）。
        periods = resolve_study_periods(datetime(2026, 12, 12, 16, 30, tzinfo=UTC))

        assert periods.today_date == date(2026, 12, 13)
        assert periods.today_start == datetime(2026, 12, 12, 16, 0, tzinfo=UTC)
        assert periods.week_start_date == date(2026, 12, 7)  # 周一
        assert periods.month_start_date == date(2026, 12, 1)
        assert periods.quarter_start_date == date(2026, 10, 1)
        assert periods.data_start_date == date(2026, 10, 1)

    def test_quarter_starts_at_calendar_quarter_first_day(self):
        assert resolve_study_periods(
            datetime(2026, 2, 15, 0, 0, tzinfo=UTC)
        ).quarter_start_date == date(2026, 1, 1)
        assert resolve_study_periods(
            datetime(2026, 5, 1, 0, 0, tzinfo=UTC)
        ).quarter_start_date == date(2026, 4, 1)
        assert resolve_study_periods(
            datetime(2026, 8, 20, 0, 0, tzinfo=UTC)
        ).quarter_start_date == date(2026, 7, 1)

    def test_data_start_includes_days_before_quarter_when_week_crosses_it(self):
        # 2026-10-01 是周四，本周一为 2026-09-28，早于季度首日。
        periods = resolve_study_periods(datetime(2026, 10, 1, 4, 0, tzinfo=UTC))

        assert periods.week_start_date == date(2026, 9, 28)
        assert periods.quarter_start_date == date(2026, 10, 1)
        assert periods.data_start_date == date(2026, 9, 28)

    def test_naive_now_is_treated_as_utc(self):
        aware = resolve_study_periods(datetime(2026, 12, 13, 4, 0, tzinfo=UTC))
        naive = resolve_study_periods(datetime(2026, 12, 13, 4, 0))

        assert naive.today_date == aware.today_date
        assert naive.today_start == aware.today_start

    def test_elapsed_seconds_today(self):
        # 中国时区 12:00 -> 已过 43200 秒。
        assert elapsed_seconds_today(datetime(2026, 12, 13, 4, 0, tzinfo=UTC)) == 43200
        assert elapsed_seconds_today(datetime(2026, 12, 12, 16, 0, tzinfo=UTC)) == 0


class TestClampHeartbeat:
    def test_keeps_seconds_within_remaining_quota(self):
        assert clamp_heartbeat_seconds(15, 0, 1800) == 15
        assert clamp_heartbeat_seconds(15, 1795, 1800) == 5

    def test_caps_single_heartbeat_at_sixty_seconds(self):
        assert clamp_heartbeat_seconds(90, 0, 1800) == 60

    def test_returns_zero_when_quota_exhausted_or_invalid(self):
        assert clamp_heartbeat_seconds(15, 1800, 1800) == 0
        assert clamp_heartbeat_seconds(15, 2000, 1800) == 0
        assert clamp_heartbeat_seconds(-5, 0, 1800) == 0
        assert clamp_heartbeat_seconds(0, 0, 1800) == 0

    def test_never_exceeds_daily_upper_bound(self):
        assert clamp_heartbeat_seconds(60, 0, 999_999) == 60
        assert MAX_DAILY_SECONDS == 86400


class TestSessionSeconds:
    def test_returns_elapsed_seconds(self):
        started = datetime(2026, 12, 13, 2, 0, tzinfo=UTC)
        submitted = datetime(2026, 12, 13, 2, 10, tzinfo=UTC)

        assert session_seconds(started, submitted) == 600

    def test_caps_at_one_hundred_twenty_minutes(self):
        started = datetime(2026, 12, 13, 2, 0, tzinfo=UTC)
        submitted = datetime(2026, 12, 13, 5, 0, tzinfo=UTC)

        assert session_seconds(started, submitted) == MAX_SESSION_SECONDS

    def test_negative_delta_returns_zero(self):
        started = datetime(2026, 12, 13, 2, 0, tzinfo=UTC)
        submitted = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)

        assert session_seconds(started, submitted) == 0

    def test_naive_times_are_treated_as_utc(self):
        assert (
            session_seconds(
                datetime(2026, 12, 13, 2, 0),
                datetime(2026, 12, 13, 3, 0),
            )
            == 3600
        )


class TestBuildStudySummary:
    NOW = datetime(2026, 12, 13, 4, 0, tzinfo=UTC)  # 中国时区 12-13 12:00

    def make_session(
        self,
        session_id: str,
        started_at: datetime,
        submitted_at: datetime,
    ) -> SubmittedSession:
        return SubmittedSession(
            session_id=session_id,
            started_at=started_at,
            submitted_at=submitted_at,
        )

    def test_sums_video_and_practice_by_china_day_and_period(self):
        videos = {
            date(2026, 12, 13): 1000,  # 今日
            date(2026, 12, 12): 2000,  # 昨日（本周、本月、本季）
            date(2026, 12, 6): 3000,  # 上周日（本月、本季，不在本周）
            date(2026, 12, 1): 0,
            date(2026, 10, 1): 500,  # 季度首日
            date(2026, 9, 30): 999,  # 季度外，应忽略
        }
        sessions = [
            # 今日 600 秒。
            self.make_session(
                "s1",
                datetime(2026, 12, 13, 2, 0, tzinfo=UTC),
                datetime(2026, 12, 13, 2, 10, tzinfo=UTC),
            ),
            # 7 小时 -> 封顶 7200 秒，按提交日 12-12 归日。
            self.make_session(
                "s2",
                datetime(2026, 12, 11, 20, 0, tzinfo=UTC),
                datetime(2026, 12, 12, 3, 0, tzinfo=UTC),
            ),
            # 12-01 的 3600 秒（本月、本季，不在本周）。
            self.make_session(
                "s3",
                datetime(2026, 12, 1, 0, 0, tzinfo=UTC),
                datetime(2026, 12, 1, 1, 0, tzinfo=UTC),
            ),
            # 季度外的会话，应忽略。
            self.make_session(
                "s4",
                datetime(2026, 9, 20, 0, 0, tzinfo=UTC),
                datetime(2026, 9, 20, 1, 0, tzinfo=UTC),
            ),
        ]

        summary = build_study_summary(self.NOW, videos, sessions)

        assert summary.today_seconds == 1600
        assert summary.week_seconds == 9200 + 1600
        assert summary.month_seconds == 3000 + 3600 + 9200 + 1600
        assert summary.quarter_seconds == 500 + 3000 + 3600 + 9200 + 1600

    def test_caps_today_at_elapsed_seconds(self):
        videos = {date(2026, 12, 13): 40000}
        sessions = [
            self.make_session(
                "s1",
                datetime(2026, 12, 13, 2, 0, tzinfo=UTC),
                datetime(2026, 12, 13, 4, 0, tzinfo=UTC),
            )
        ]

        summary = build_study_summary(self.NOW, videos, sessions)

        # 40000 + 7200 > 43200（12:00 已过秒数）。
        assert summary.today_seconds == 43200
        assert summary.week_seconds == 43200

    def test_caps_single_day_total_at_86400(self):
        now = datetime(2026, 12, 13, 15, 59, tzinfo=UTC)  # 中国时区 23:59
        videos = {date(2026, 12, 13): MAX_DAILY_SECONDS}
        sessions = [
            self.make_session(
                "s1",
                datetime(2026, 12, 13, 2, 0, tzinfo=UTC),
                datetime(2026, 12, 13, 4, 0, tzinfo=UTC),
            )
        ]

        summary = build_study_summary(now, videos, sessions)

        assert summary.today_seconds == 86340
        assert summary.week_seconds == 86340

    def test_empty_input_returns_zeros(self):
        summary = build_study_summary(self.NOW, {}, [])

        assert summary.today_seconds == 0
        assert summary.week_seconds == 0
        assert summary.month_seconds == 0
        assert summary.quarter_seconds == 0

    def test_china_midnight_utc_conversion(self):
        assert china_midnight_utc(date(2026, 12, 13)) == datetime(2026, 12, 12, 16, 0, tzinfo=UTC)
