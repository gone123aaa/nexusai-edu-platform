"""站内学习时长的确定性规则（D-36）。

口径（见 `docs/contracts/api/analytics.md` §11）：
- 统计时区为中国时区自然日；今日 00:00、本周一 00:00、当月 1 日 00:00、
  自然季度首日 00:00 为各区间起点；
- 视频秒数来自 `study_time_daily`，练习/考试时长由会话起止时间实时计算；
- 单次视频心跳最多 60 秒，当日视频秒数不超过当日已过秒数；
- 单次练习/考试最多 7200 秒（120 分钟），按提交日（中国时区）归日；
- 每日合计不超过 86400 秒，今日合计不超过当日已过秒数。

本模块只依赖标准库与共享时间工具，不访问数据库、HTTP 或 LLM。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from contexts.learning_analytics.domain.models import StudySummary, SubmittedSession
from shared.common.util.date_util import CHINA_TZ, utcnow

# 单次视频心跳上限（契约 §11.1）。
MAX_HEARTBEAT_SECONDS = 60

# 单次练习/考试时长上限：120 分钟（契约 §11.2）。
MAX_SESSION_SECONDS = 120 * 60

# 单个自然日合计上限（契约 §11.2）。
MAX_DAILY_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class StudyPeriods:
    """一次学习时长统计用到的时间区间（全部按中国时区计算）。

    Attributes:
        now_utc: 本次统计的当前时刻（UTC）。
        today_date: 中国时区的今天。
        today_start: 今日 00:00 对应的 UTC 时刻。
        week_start_date: 本周一（中国时区）。
        month_start_date: 当月 1 日（中国时区）。
        quarter_start_date: 本自然季度首日（中国时区）。
        data_start_date: 汇总需要读取的最早日期。
            周一可能落在季度首日之前（例如季度首日为周四），
            因此取 `min(week_start_date, quarter_start_date)`。
    """

    now_utc: datetime
    today_date: date
    today_start: datetime
    week_start_date: date
    month_start_date: date
    quarter_start_date: date
    data_start_date: date

    def start_utc(self, start_date: date) -> datetime:
        """把中国时区某日 00:00 换算成 UTC 时刻。"""
        return china_midnight_utc(start_date)


def as_utc(value: datetime) -> datetime:
    """统一成带 UTC 时区的时间；naive 按 UTC 解释（D-24）。"""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def china_midnight_utc(day: date) -> datetime:
    """中国时区某日 00:00 对应的 UTC 时刻。"""
    return datetime(day.year, day.month, day.day, tzinfo=CHINA_TZ).astimezone(UTC)


def resolve_study_periods(now: datetime | None = None) -> StudyPeriods:
    """计算今日 / 本周 / 本月 / 本季度的起止边界。

    Args:
        now: 当前时刻；缺省取系统 UTC 时间。naive 时间按 UTC 解释。

    Returns:
        各区间起点（UTC 时刻）与需要读取的最早日期。
    """
    now_utc = as_utc(now) if now is not None else utcnow()
    today = now_utc.astimezone(CHINA_TZ).date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    quarter_first_month = ((today.month - 1) // 3) * 3 + 1
    quarter_start = date(today.year, quarter_first_month, 1)
    return StudyPeriods(
        now_utc=now_utc,
        today_date=today,
        today_start=china_midnight_utc(today),
        week_start_date=week_start,
        month_start_date=month_start,
        quarter_start_date=quarter_start,
        data_start_date=min(week_start, quarter_start),
    )


def elapsed_seconds_today(now: datetime | None = None) -> int:
    """今日已经过去的秒数（中国时区 00:00 起），限制在 0–86400。"""
    periods = resolve_study_periods(now)
    elapsed = int((periods.now_utc - periods.today_start).total_seconds())
    return max(0, min(elapsed, MAX_DAILY_SECONDS))


def clamp_heartbeat_seconds(seconds: int, current_seconds: int, elapsed_today: int) -> int:
    """计算一次心跳实际可计入的秒数。

    Args:
        seconds: 客户端上报的秒数。
        current_seconds: 当日已累计的视频秒数。
        elapsed_today: 今日已经过去的秒数，作为当日上限。

    Returns:
        实际计入的秒数：不超过 60 秒，也不超过当日剩余额度；
        上报值非法或已无额度时返回 0。
    """
    requested = max(0, min(int(seconds), MAX_HEARTBEAT_SECONDS))
    remaining = max(0, min(elapsed_today, MAX_DAILY_SECONDS) - max(0, current_seconds))
    return min(requested, remaining)


def session_seconds(started_at: datetime, submitted_at: datetime) -> int:
    """计算单次练习/考试的作答秒数。

    提交早于开始、时间缺失等异常情况返回 0；超过 120 分钟按 7200 秒封顶。
    """
    delta = int((as_utc(submitted_at) - as_utc(started_at)).total_seconds())
    return max(0, min(delta, MAX_SESSION_SECONDS))


def build_study_summary(
    now: datetime | None,
    video_seconds_by_date: Mapping[date, int],
    sessions: Sequence[SubmittedSession],
) -> StudySummary:
    """汇总今日 / 本周 / 本月 / 本季度学习秒数。

    Args:
        now: 当前时刻；缺省取系统 UTC 时间。
        video_seconds_by_date: 中国时区日期 → 当日视频秒数。
        sessions: 已提交的练习/考试会话（可包含区间外的记录，内部会过滤）。

    Returns:
        四个区间的学习秒数。

    每日先合计视频与练习时长并按 86400 秒封顶；今日再按当日已过秒数封顶。
    今日封顶后的值同时参与本周 / 本月 / 本季度汇总，避免同一份额度口径不一致。
    """
    periods = resolve_study_periods(now)
    daily: dict[date, int] = {}
    for day, seconds in video_seconds_by_date.items():
        if periods.data_start_date <= day <= periods.today_date:
            daily[day] = daily.get(day, 0) + max(0, int(seconds))

    for session in sessions:
        day = as_utc(session.submitted_at).astimezone(CHINA_TZ).date()
        if not periods.data_start_date <= day <= periods.today_date:
            continue
        daily[day] = daily.get(day, 0) + session_seconds(session.started_at, session.submitted_at)

    for day, seconds in daily.items():
        daily[day] = min(seconds, MAX_DAILY_SECONDS)

    today_seconds = min(daily.get(periods.today_date, 0), elapsed_seconds_today(periods.now_utc))
    daily[periods.today_date] = today_seconds
    return StudySummary(
        today_seconds=today_seconds,
        week_seconds=sum(
            seconds for day, seconds in daily.items() if day >= periods.week_start_date
        ),
        month_seconds=sum(
            seconds for day, seconds in daily.items() if day >= periods.month_start_date
        ),
        quarter_seconds=sum(
            seconds for day, seconds in daily.items() if day >= periods.quarter_start_date
        ),
    )
