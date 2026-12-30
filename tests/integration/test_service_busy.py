"""Group H: lock contention and other database errors."""

import sqlite3

import pytest
from sqlalchemy.exc import OperationalError

from app.core.errors import DatabaseBusyError
from app.db.session import create_db_engine, create_session_factory
from app.services.summary import get_summary
from app.services.transactions import TransactionService
from tests.conftest import query


@pytest.fixture
def quick(db_path):
    engine = create_db_engine(db_path, busy_timeout_ms=150)
    yield engine
    engine.dispose()


@pytest.fixture
def holder(db_path):
    connection = sqlite3.connect(db_path, isolation_level=None)
    yield connection
    connection.close()


def descriptions(path):
    return [r[0] for r in query(path, "SELECT description FROM transactions ORDER BY id")]


@pytest.mark.parametrize("operation", [
    lambda s: s.create_transaction("new", "1", "expense"),
    lambda s: s.reclassify_transaction(1, "Travel"),
    lambda s: s.delete_transaction(1),
])
def test_writes_report_busy_and_recover(db_path, engine, quick, holder, operation):
    with create_session_factory(quick)() as session:
        service = TransactionService(session)
        service.create_transaction("Uber", "5", "expense")
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(DatabaseBusyError) as caught:
            operation(service)
        assert caught.value.code == "DATABASE_BUSY" and "locked" not in caught.value.message
        assert not session.in_transaction() and quick.pool.checkedout() == 0
        assert descriptions(db_path) == ["Uber"]
        holder.execute("ROLLBACK")
        operation(service)


def test_busy_at_commit_releases_everything(db_path, quick, holder):
    """Without WAL a reader blocks COMMIT itself, after the insert already ran."""
    holder.execute("BEGIN")
    holder.execute("SELECT * FROM transactions").fetchall()
    with create_session_factory(quick)() as session:
        service = TransactionService(session)
        with pytest.raises(DatabaseBusyError):
            service.create_transaction("Uber", "5", "expense")
        holder.execute("ROLLBACK")
        holder.execute("BEGIN IMMEDIATE")  # our write lock is gone
        holder.execute("ROLLBACK")
        assert descriptions(db_path) == []
        service.create_transaction("Uber", "5", "expense")
    assert descriptions(db_path) == ["Uber"]


def test_busy_read(db_path, quick, holder):
    holder.execute("BEGIN EXCLUSIVE")  # only blocks readers without WAL
    with create_session_factory(quick)() as session:
        for read in (lambda: TransactionService(session).list_transactions(), lambda: get_summary(session)):
            with pytest.raises(DatabaseBusyError):
                read()


def test_other_database_errors_are_preserved(tmp_path):
    engine = create_db_engine(tmp_path / "empty.db")  # no tables
    with create_session_factory(engine)() as session:
        with pytest.raises(OperationalError, match="no such table"):
            TransactionService(session).create_transaction("x", "1", "expense")
        assert not session.in_transaction()
    engine.dispose()
