"""Column types."""

from datetime import datetime, timezone

from sqlalchemy.dialects import sqlite
from sqlalchemy.types import TypeDecorator


class _SqliteTimestamp(sqlite.DATETIME):
    """SQLite datetime handling, declared as TIMESTAMP in DDL."""

    __visit_name__ = "TIMESTAMP"


class UtcTimestamp(TypeDecorator):
    """Aware UTC datetime in Python, 'YYYY-MM-DD HH:MM:SS' text in SQLite.

    Aware values are converted to UTC and truncated to whole seconds. Naive values
    are rejected: they are never assumed to be UTC or local time. Stored values are
    UTC by contract, so they are read back with UTC attached.
    """

    impl = _SqliteTimestamp(truncate_microseconds=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("naive datetime rejected; pass a timezone-aware datetime")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=timezone.utc)
