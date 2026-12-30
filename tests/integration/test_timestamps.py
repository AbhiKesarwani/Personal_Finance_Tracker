"""Group D: storage format, UTC handling and month boundaries."""

import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import StatementError

from app.core.clock import utc_now
from app.db.models import Transaction
from tests.conftest import INSERT, query

UTC = timezone.utc
FORMAT = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
BOUNDARIES = ["2026-11-30 23:59:59", "2026-12-01 00:00:00",
              "2026-12-31 23:59:59", "2027-01-01 00:00:00"]


def row(**changes):
    return Transaction(**{"description": "x", "amount": -1.0, "transaction_type": "expense", **changes})


def parse(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)


def stored(path):
    return [r[0] for r in query(path, "SELECT timestamp FROM transactions ORDER BY id")]


def test_clock_is_aware_utc_whole_seconds():
    now = utc_now()
    assert now.utcoffset() == timedelta(0) and now.microsecond == 0


def test_application_timestamp(db_path, factory):
    with factory() as s:
        s.add(row(timestamp=datetime(2026, 12, 5, 10, 30, 15, 999999, tzinfo=UTC)))
        s.commit()
    assert stored(db_path) == ["2026-12-05 10:30:15"]        # truncated, not rounded
    with factory() as s:
        assert s.scalars(select(Transaction)).one().timestamp == datetime(2026, 12, 5, 10, 30, 15, tzinfo=UTC)


def test_database_default_timestamp(db_path, factory):
    before = utc_now()
    with factory() as s:
        s.add(row())
        s.add(row(timestamp=None))  # ORM omits None, so the default applies
        s.commit()
    assert all(FORMAT.fullmatch(value) for value in stored(db_path))
    with factory() as s:
        for item in s.scalars(select(Transaction)):
            assert item.timestamp.utcoffset() == timedelta(0)
            assert before <= item.timestamp <= utc_now()


def test_multi_row_orm_insert(db_path, factory):
    with factory() as s:
        items = [row(), row(), row()]
        s.add_all(items)
        s.commit()
    assert [item.id for item in items] == [1, 2, 3]


def test_offset_converted_to_utc(db_path, factory):
    ist = timezone(timedelta(hours=5, minutes=30))
    with factory() as s:
        s.add(row(timestamp=datetime(2026, 12, 1, 5, 29, 59, tzinfo=ist)))
        s.commit()
    assert stored(db_path) == ["2026-11-30 23:59:59"]


def test_naive_datetime_rejected_on_write_and_in_filters(db_path, factory):
    with factory() as s:
        s.add(row(timestamp=datetime(2026, 12, 1)))
        with pytest.raises(StatementError, match="naive datetime rejected"):
            s.commit()
    with factory() as s:
        with pytest.raises(StatementError, match="naive datetime rejected"):
            s.scalars(select(Transaction).where(Transaction.timestamp >= datetime(2026, 12, 1))).all()
    assert stored(db_path) == []


@pytest.mark.parametrize("start,end,expected", [
    ((2026, 11, 1), (2026, 12, 1), BOUNDARIES[:1]),
    ((2026, 12, 1), (2027, 1, 1), BOUNDARIES[1:3]),
    ((2027, 1, 1), (2027, 2, 1), BOUNDARIES[3:]),
])
def test_half_open_month_filter(db_path, factory, start, end, expected):
    for text in BOUNDARIES:                      # as raw SQL and seed data write
        query(db_path, INSERT, ("raw", -1.0, "expense", None, 1, text))
    with factory() as s:                         # and as the application writes
        s.add_all(row(timestamp=parse(text)) for text in BOUNDARIES)
        s.commit()
        found = s.scalars(select(Transaction.timestamp).where(
            Transaction.timestamp >= datetime(*start, tzinfo=UTC),
            Transaction.timestamp < datetime(*end, tzinfo=UTC))).all()
    assert sorted(found) == sorted([parse(t) for t in expected] * 2)
    assert sorted(stored(db_path)) == sorted(BOUNDARIES * 2)
