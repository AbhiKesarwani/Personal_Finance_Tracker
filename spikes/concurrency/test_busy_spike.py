"""EXPERIMENTAL SP-07: lock timeout behaviour."""

import sqlite3
import threading
import time

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from common import Txn, create_atomic, init_db, is_busy_error, make_engine

TIMEOUT_MS = 300


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "busy.db"
    engine = make_engine(path, busy_timeout_ms=TIMEOUT_MS)
    init_db(engine)
    holder = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    yield path, engine, holder
    holder.close()
    engine.dispose()


def rows(engine):
    with Session(engine) as s:
        return s.scalar(select(func.count()).select_from(Txn))


def test_timeout_is_identifiable_and_recoverable(setup):
    _, engine, holder = setup
    holder.execute("BEGIN IMMEDIATE")
    began = time.monotonic()
    with pytest.raises(OperationalError) as caught:
        create_atomic(engine, "Uber", -100)
    elapsed = time.monotonic() - began
    assert TIMEOUT_MS / 1000 * 0.9 <= elapsed < 2
    assert caught.value.orig.sqlite_errorcode == sqlite3.SQLITE_BUSY
    assert caught.value.orig.sqlite_errorname == "SQLITE_BUSY"
    assert is_busy_error(caught.value)
    print(f"\nbusy after {elapsed:.3f}s: {caught.value.orig}")
    assert rows(engine) == 0                     # reads work while the lock is held
    assert engine.pool.checkedout() == 0         # connection returned to the pool
    holder.execute("ROLLBACK")
    create_atomic(engine, "Uber", -100)          # same pool, same connection
    assert rows(engine) == 1


def test_waiter_succeeds_if_lock_released_in_time(setup):
    _, engine, holder = setup
    holder.execute("BEGIN IMMEDIATE")
    threading.Timer(0.1, lambda: holder.execute("COMMIT")).start()
    create_atomic(engine, "Uber", -100)
    assert rows(engine) == 1


def test_other_operational_errors_are_not_busy(setup):
    path, engine, _ = setup
    with pytest.raises(OperationalError) as missing:
        with engine.connect() as c:
            c.exec_driver_sql("SELECT * FROM nope")
    assert not is_busy_error(missing.value)
    ro = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError) as readonly:
        ro.execute("DELETE FROM transactions")
    assert not is_busy_error(readonly.value)
    ro.close()
    assert not is_busy_error(ValueError("database is locked"))  # message text is not trusted
