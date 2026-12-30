"""Group E: session lifecycle and transaction control.

These test the locking primitive only. Duplicate protection does not exist yet.
"""

import sqlite3
import threading

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db import session as db_session
from app.db.models import Transaction
from app.db.session import (begin_immediate, create_db_engine, create_session_factory,
                            get_db, is_busy_error)
from tests.conftest import query


def row(description="x"):
    return Transaction(description=description, amount=-1.0, transaction_type="expense")


def count(session):
    return session.scalar(select(func.count()).select_from(Transaction))


def begins(engine):
    seen = []
    event.listen(engine, "before_cursor_execute",
                 lambda conn, cur, sql, *a: seen.append(sql) if sql.startswith("BEGIN") else None)
    return seen


@pytest.fixture
def holder(db_path):
    connection = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
    yield connection
    connection.close()


def test_reads_are_deferred_and_immediate_does_not_stick(engine, factory):
    seen = begins(engine)
    with factory() as s:
        count(s)
    with factory() as s:
        begin_immediate(s)
        s.add(row())
        s.commit()
    with factory() as s:
        count(s)
    assert seen == ["BEGIN DEFERRED", "BEGIN IMMEDIATE", "BEGIN DEFERRED"]


def test_begin_immediate_takes_the_lock_at_once(engine, factory, holder):
    with factory() as s:
        begin_immediate(s)
        holder.execute("PRAGMA busy_timeout=0")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            holder.execute("BEGIN IMMEDIATE")
    holder.execute("BEGIN IMMEDIATE")            # released when the session closed


def test_begin_immediate_refuses_a_session_in_use(factory):
    with factory() as s:
        count(s)
        with pytest.raises(RuntimeError, match="before the session is used"):
            begin_immediate(s)
        s.commit()
        begin_immediate(s)                       # allowed again after commit


def test_unknown_begin_mode_rejected(engine):
    with pytest.raises(ValueError, match="unsupported"):
        with engine.connect().execution_options(sqlite_begin_mode="EXCLUSIVE; DROP") as c:
            c.exec_driver_sql("SELECT 1")


def test_commit_rollback_and_independent_sessions(factory):
    with factory() as writer, factory() as reader:
        writer.add(row())
        writer.flush()
        assert count(reader) == 0
        reader.commit()
        writer.commit()
        assert count(reader) == 1
        writer.add(row())
        writer.flush()
        writer.rollback()
        assert count(writer) == 1


def test_open_reader_keeps_snapshot_and_does_not_block_writer(factory):
    with factory() as reader, factory() as writer:
        assert count(reader) == 0
        begin_immediate(writer)
        writer.add(row())
        writer.commit()
        assert count(reader) == 0
        reader.commit()
        assert count(reader) == 1


def test_reader_not_blocked_while_write_lock_held(db_path, engine, holder):
    holder.execute("BEGIN IMMEDIATE")
    fast = create_db_engine(db_path, busy_timeout_ms=50)
    with Session(fast) as s:
        assert count(s) == 0
    fast.dispose()


def test_busy_timeout_then_recovery(db_path, engine, holder):
    quick = create_db_engine(db_path, busy_timeout_ms=200)
    holder.execute("BEGIN IMMEDIATE")
    with create_session_factory(quick)() as s:
        with pytest.raises(OperationalError) as caught:
            begin_immediate(s)
        assert is_busy_error(caught.value)
        assert not s.in_transaction() and quick.pool.checkedout() == 0
        holder.execute("ROLLBACK")
        begin_immediate(s)                       # same session works after release
        s.add(row())
        s.commit()
        assert count(s) == 1
    quick.dispose()


def test_non_busy_errors_are_not_classified_busy(engine):
    with pytest.raises(OperationalError) as caught:
        with engine.connect() as c:
            c.exec_driver_sql("SELECT * FROM missing")
    assert not is_busy_error(caught.value)


def test_wal_and_busy_timeout(db_path, engine):
    with engine.connect() as c:
        assert c.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert c.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
    other = create_db_engine(db_path, busy_timeout_ms=1234)
    with other.connect() as c:
        assert c.exec_driver_sql("PRAGMA busy_timeout").scalar() == 1234
    other.dispose()


def test_connecting_does_not_change_journal_mode(db_path):
    engine = create_db_engine(db_path)
    with Session(engine) as s:
        count(s)
    engine.dispose()
    assert query(db_path, "PRAGMA journal_mode") == [("delete",)]


def test_lock_primitive_serializes_20_threads(factory):
    """Check-then-insert under begin_immediate inserts once. Not the duplicate service."""
    barrier, errors = threading.Barrier(20, timeout=20), []

    def worker():
        try:
            barrier.wait()
            with factory() as s:
                begin_immediate(s)
                if count(s) == 0:
                    s.add(row())
                    s.commit()
        except Exception as exc:  # surfaced by the assertion below
            errors.append(exc)

    for _ in range(5):
        with factory() as s:
            s.query(Transaction).delete()
            s.commit()
        threads = [threading.Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        with factory() as s:
            assert errors == [] and count(s) == 1


@pytest.fixture
def client(db_path, monkeypatch):
    monkeypatch.setenv("FINTRACK_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("FINTRACK_BUSY_TIMEOUT_MS", "200")
    api = FastAPI()

    @api.post("/ok")
    def ok(db: Session = Depends(get_db)):
        begin_immediate(db)
        db.add(row("kept"))
        db.commit()

    @api.post("/forgot")
    def forgot(db: Session = Depends(get_db)):
        begin_immediate(db)
        db.add(row("never committed"))
        db.flush()

    @api.post("/boom")
    def boom(db: Session = Depends(get_db)):
        begin_immediate(db)
        db.add(row("failed"))
        db.flush()
        raise RuntimeError("boom")

    with TestClient(api, raise_server_exceptions=False) as test_client:
        yield test_client


def test_get_db_in_fastapi(client, db_path):
    assert client.post("/forgot").status_code == 200
    assert client.post("/boom").status_code == 500
    assert client.post("/ok").status_code == 200   # no lock left behind by either
    assert query(db_path, "SELECT description FROM transactions") == [("kept",)]
    assert db_session.get_engine().pool.checkedout() == 0
