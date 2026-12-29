"""EXPERIMENTAL SP-04: storage format, month boundaries, serialization."""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel
from sqlalchemy import Column, DateTime, Integer, MetaData, Table, create_engine, select
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Session

from common import Txn, init_db, make_engine

UTC = timezone.utc
BOUNDARIES = ["2026-11-30 23:59:59", "2026-12-01 00:00:00",
              "2026-12-31 23:59:59", "2027-01-01 00:00:00"]


def parse(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)


def month_bounds(month: str):
    year, number = int(month[:4]), int(month[5:])
    start = datetime(year, number, 1, tzinfo=UTC)
    end = datetime(year + number // 12, number % 12 + 1, 1, tzinfo=UTC)
    return start, end


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(tmp_path / "ts.db")
    init_db(engine)
    yield engine
    engine.dispose()


def test_current_timestamp_format():
    value = sqlite3.connect(":memory:").execute("SELECT CURRENT_TIMESTAMP").fetchone()[0]
    assert datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    assert len(value) == 19


def test_default_sqlalchemy_datetime_loses_boundary_rows():
    engine = create_engine("sqlite://")
    table = Table("t", MetaData(), Column("id", Integer, primary_key=True), Column("ts", DateTime))
    table.metadata.create_all(engine)
    with engine.begin() as c:
        c.exec_driver_sql("INSERT INTO t(ts) VALUES ('2026-12-01 00:00:00')")  # CURRENT_TIMESTAMP style
        c.execute(table.insert().values(ts=datetime(2026, 12, 1)))
        stored = [r[0] for r in c.exec_driver_sql("SELECT ts FROM t ORDER BY id")]
        assert stored == ["2026-12-01 00:00:00", "2026-12-01 00:00:00.000000"]
        found = c.execute(select(table).where(table.c.ts >= datetime(2026, 12, 1))).all()
        assert len(found) == 1          # the CURRENT_TIMESTAMP row is silently lost
        print(f"\nstored={stored}; rows matching ts >= 2026-12-01 with default DateTime: {len(found)}/2")


@pytest.mark.parametrize("month,expected", [
    ("2026-11", BOUNDARIES[:1]), ("2026-12", BOUNDARIES[1:3]), ("2027-01", BOUNDARIES[3:])])
def test_month_filtering_with_mixed_writers(engine, month, expected):
    raw = engine.raw_connection()            # as CURRENT_TIMESTAMP / seed_data.sql would write
    for text in BOUNDARIES:
        raw.cursor().execute("INSERT INTO transactions(description,amount,transaction_type,timestamp) "
                             "VALUES ('raw',-1.0,'expense',?)", (text,))
    raw.commit()
    raw.close()
    with Session(engine) as s:               # and as the ORM writes
        s.add_all(Txn(description="orm", amount=-1.0, transaction_type="expense",
                      timestamp=parse(text).replace(microsecond=999999)) for text in BOUNDARIES)
        s.commit()
        start, end = month_bounds(month)
        rows = s.scalars(select(Txn).where(Txn.timestamp >= start, Txn.timestamp < end)).all()
        assert sorted(r.timestamp for r in rows) == sorted([parse(t) for t in expected] * 2)
    with engine.connect() as c:
        stored = [r[0] for r in c.exec_driver_sql("SELECT timestamp FROM transactions")]
    assert sorted(stored) == sorted(BOUNDARIES * 2)


def test_server_default_reads_back_as_aware_utc(engine):
    with Session(engine) as s:
        row = Txn(description="x", amount=1.0, transaction_type="income")
        s.add(row)
        s.commit()
        assert row.timestamp.tzinfo is UTC
        assert abs(datetime.now(UTC) - row.timestamp) < timedelta(seconds=5)


def test_offsets_are_converted_and_naive_rejected(engine):
    ist = timezone(timedelta(hours=5, minutes=30))
    with Session(engine) as s:
        s.add(Txn(description="x", amount=1.0, transaction_type="income",
                  timestamp=datetime(2027, 1, 1, 5, 29, 59, tzinfo=ist)))
        s.commit()
        assert s.connection().exec_driver_sql("SELECT timestamp FROM transactions").scalar() \
            == "2026-12-31 23:59:59"
    with Session(engine) as s:
        s.add(Txn(description="x", amount=1.0, transaction_type="income", timestamp=datetime(2027, 1, 1)))
        with pytest.raises(StatementError, match="naive datetime rejected"):
            s.commit()


def test_iso_8601_z_serialization():
    class Out(BaseModel):
        timestamp: datetime
    assert Out(timestamp=parse(BOUNDARIES[2])).model_dump_json() == '{"timestamp":"2026-12-31T23:59:59Z"}'
    assert Out(timestamp=datetime(2026, 1, 1)).model_dump_json() == '{"timestamp":"2026-01-01T00:00:00"}'  # naive: no Z


def test_extreme_month_overflows_python_datetime():
    with pytest.raises(ValueError):
        month_bounds("9999-12")   # Phase 02 must turn this into 422 (or an open-ended interval)


def test_whole_second_precision_limitation():
    created = datetime(2026, 12, 1, 10, 0, 0, 999000, tzinfo=UTC)
    retry = datetime(2026, 12, 1, 10, 1, 0, 0, tzinfo=UTC)
    true_age = (retry - created).total_seconds()
    stored_age = (retry.replace(microsecond=0) - created.replace(microsecond=0)).total_seconds()
    assert true_age == pytest.approx(59.001) and stored_age == 60   # accepted up to ~1s early
