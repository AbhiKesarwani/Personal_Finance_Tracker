"""EXPERIMENTAL SP-02: duplicate rules and lock behaviour."""

import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from common import (BEGIN_MODE, Duplicate, Txn, create_atomic, init_db, make_engine,
                    normalize_description)
from money_spike import parse_amount, signed_paise

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(tmp_path / "t.db")
    init_db(engine)
    yield engine
    engine.dispose()


def add(engine, description="Uber ride", amount="12.50", kind="expense", at=NOW):
    paise = signed_paise(parse_amount(amount), kind)
    return create_atomic(engine, description, paise, clock=lambda: at)


@pytest.mark.parametrize("kwargs,duplicate", [
    ({"description": "UBER RIDE"}, True),
    ({"description": "  uber \t  ride "}, True),
    ({"description": "\uff35ber ride"}, True),          # NFKC full-width U
    ({"amount": "12.5"}, True),
    ({"amount": 12.5}, True),
    ({"amount": "12.51"}, False),
    ({"description": "Uber eats"}, False),
    ({"kind": "income"}, False),
    ({"description": "Uber ride!"}, False),             # punctuation preserved
    ({"description": "Uber-ride"}, False),
])
def test_duplicate_matching(engine, kwargs, duplicate):
    add(engine)
    if duplicate:
        with pytest.raises(Duplicate):
            add(engine, **kwargs)
    else:
        add(engine, **kwargs)


def test_curly_apostrophe(engine):
    add(engine, description="McDonald\u2019s")
    with pytest.raises(Duplicate):
        add(engine, description="mcdonald's")
    assert normalize_description("Stra\u00dfe") == "strasse"


@pytest.mark.parametrize("age,duplicate", [(0, True), (59, True), (60, False), (61, False), (-1, False)])
def test_window_boundaries(engine, age, duplicate):
    add(engine, at=NOW - timedelta(seconds=age))     # age -1 == future-dated row
    if duplicate:
        with pytest.raises(Duplicate):
            add(engine)
    else:
        add(engine)


def test_rejected_duplicate_rolls_back_and_releases_lock(engine, tmp_path):
    add(engine)
    with pytest.raises(Duplicate):
        add(engine)
    other = make_engine(tmp_path / "t.db", busy_timeout_ms=100)
    create_atomic(other, "Rent", -100, clock=lambda: NOW)


def test_reads_stay_deferred_and_are_not_blocked_by_writer(engine, tmp_path):
    add(engine)
    reader = make_engine(tmp_path / "t.db", busy_timeout_ms=100)
    statements = []
    event.listen(reader, "before_cursor_execute", lambda *a: statements.append(a[2]))
    with Session(engine) as writer:
        writer.connection(execution_options={BEGIN_MODE: "IMMEDIATE"})
        writer.add(Txn(description="pending", amount=-1.0, transaction_type="expense", timestamp=NOW))
        writer.flush()
        began = time.monotonic()
        with Session(reader) as s:
            assert s.scalar(select(func.count()).select_from(Txn)) == 1  # uncommitted row invisible
        assert time.monotonic() - began < 0.1
        writer.rollback()
    assert statements[0] == "BEGIN DEFERRED"
    assert not any("IMMEDIATE" in s for s in statements)


def test_open_read_does_not_block_writer_commit(engine):
    add(engine)
    with Session(engine) as reader:
        assert reader.scalar(select(func.count()).select_from(Txn)) == 1
        add(engine, description="Rent")                       # commits while read is open
        assert reader.scalar(select(func.count()).select_from(Txn)) == 1  # stable snapshot


def test_pragmas(engine):
    with engine.connect() as c:
        assert c.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert c.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
