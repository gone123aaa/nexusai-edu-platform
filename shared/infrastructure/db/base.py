from sqlalchemy.orm import DeclarativeBase

from shared.common.util.date_util import china_today_start_utc, utcnow


class Base(DeclarativeBase):
    """SQLAlchemy 2.x declarative base shared by all ORM models."""


__all__ = ["Base", "china_today_start_utc", "utcnow"]
