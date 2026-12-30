"""Group E: the production duplicate protection."""

import collections
import threading
from datetime import datetime, timedelta, timezone

import pytest

from app.core.errors import DuplicateTransactionError, ValidationError
from app.services.transactions import TransactionService
from tests.conftest import INSERT, query

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)


def create(factory, description="Uber ride", amount="12.50", kind="expense", at=NOW, window=60):
    with factory() as session:
        service = TransactionService(session, clock=lambda: at, duplicate_window_seconds=window)
        return service.create_transaction(description, amount, kind)


def rows(path):
    return query(path, "SELECT COUNT(*) FROM transactions")[0][0]


@pytest.mark.parametrize("change,duplicate", [
    ({}, True), ({"description": "  UBER   RIDE  "}, True), ({"amount": "12.5"}, True),
    ({"amount": 12.5}, True), ({"amount": "12.51"}, False), ({"description": "Uber eats"}, False),
    ({"description": "Uber-Ride"}, False), ({"description": "Uber ride!"}, False),
    ({"kind": "income"}, False),
])
def test_matching(factory, db_path, change, duplicate):
    first = create(factory)
    if duplicate:
        with pytest.raises(DuplicateTransactionError) as caught:
            create(factory, **change)
        assert caught.value.code == "DUPLICATE_TRANSACTION"
        assert caught.value.details == {"existing_id": first.id, "window_seconds": 60}
    else:
        create(factory, **change)
    assert rows(db_path) == (1 if duplicate else 2)


def test_curly_apostrophe(factory):
    create(factory, description="McDonald\u2019s")
    with pytest.raises(DuplicateTransactionError):
        create(factory, description="mcdonald's")


@pytest.mark.parametrize("age,duplicate", [(0, True), (59, True), (60, False), (61, False), (-1, False)])
def test_window(factory, age, duplicate):
    create(factory, at=NOW - timedelta(seconds=age))  # -1 is a future-dated row
    if duplicate:
        with pytest.raises(DuplicateTransactionError):
            create(factory)
    else:
        create(factory)


def test_configured_window(factory):
    create(factory, at=NOW - timedelta(seconds=10), window=10)
    create(factory, window=10)


def test_row_written_by_raw_sql_is_matched(factory, db_path):
    query(db_path, INSERT, ("uber  ride", -12.5, "expense", None, 1, "2026-12-15 11:59:30"))
    with pytest.raises(DuplicateTransactionError):
        create(factory)


def test_rejection_rolls_back_and_releases_lock(factory, db_path, engine):
    create(factory)
    with factory() as session:
        service = TransactionService(session, clock=lambda: NOW)
        with pytest.raises(DuplicateTransactionError):
            service.create_transaction("Uber ride", "12.50", "expense")
        assert not session.in_transaction()
        service.create_transaction("Rent", "1", "expense")  # same session is reusable
    assert rows(db_path) == 2 and engine.pool.checkedout() == 0


def test_clock_is_read_after_the_write_lock(factory, db_path):
    import sqlite3
    observed = []

    def clock():
        other = sqlite3.connect(db_path, isolation_level=None, timeout=0)
        try:
            other.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            observed.append(str(exc))
        finally:
            other.close()
        return NOW

    with factory() as session:
        TransactionService(session, clock=clock).create_transaction("x", "1", "expense")
    assert observed == ["database is locked"]


def test_naive_clock_rejected_without_writing(factory, db_path):
    with pytest.raises(ValueError, match="aware"):
        create(factory, at=datetime(2026, 12, 1))
    assert rows(db_path) == 0


def test_invalid_input_never_takes_the_lock(factory, db_path):
    def clock():
        raise AssertionError("clock must not be reached")

    with factory() as session:
        with pytest.raises(ValidationError):
            TransactionService(session, clock=clock).create_transaction("Rent", "5", "income")
        assert not session.in_transaction()
    assert rows(db_path) == 0


@pytest.mark.parametrize("run", range(1, 8))
def test_twenty_concurrent_requests(factory, db_path, engine, run):
    barrier, outcomes = threading.Barrier(20, timeout=30), []

    def worker():
        try:
            barrier.wait()
            with factory() as session:
                TransactionService(session).create_transaction("Uber ride", "12.50", "expense")
            outcomes.append("inserted")
        except DuplicateTransactionError:
            outcomes.append("duplicate")
        except Exception as exc:
            outcomes.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    result, persisted = collections.Counter(outcomes), rows(db_path)
    print(f"\nrun {run}: requests={len(outcomes)} {dict(result)} rows={persisted}")
    assert result == {"inserted": 1, "duplicate": 19} and persisted == 1
    assert engine.pool.checkedout() == 0
