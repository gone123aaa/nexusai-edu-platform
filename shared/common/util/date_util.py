from datetime import UTC, datetime, timedelta, timezone

CHINA_TZ = timezone(timedelta(hours=8))


def utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def china_today_start_utc(now: datetime | None = None) -> datetime:
    """Return China (UTC+8) natural-day 00:00:00 converted to UTC."""
    current_utc = now.astimezone(UTC) if now is not None else utcnow()
    china_now = current_utc.astimezone(CHINA_TZ)
    china_midnight = china_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return china_midnight.astimezone(UTC)


def to_iso_utc(dt: datetime) -> str:
    """Format a datetime as an ISO 8601 UTC string."""
    aware = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return aware.isoformat()
