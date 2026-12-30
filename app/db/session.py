"""Engine, session lifecycle and transaction control.

Transaction ownership contract:
- get_db owns the Session's lifetime. It never commits.
- The service layer owns the transaction: begin_immediate(), commit(), rollback().
- Repositories receive the Session, run queries and may flush. They never
  begin, commit or roll back.
- A Session is used by one thread at a time and never shared between requests.
"""

import sqlite3
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

BEGIN_MODE_OPTION = "sqlite_begin_mode"


def create_db_engine(database_path: Path, busy_timeout_ms: int = 5000, **engine_kwargs) -> Engine:
    """Create an engine where SQLAlchemy, not the sqlite3 driver, issues BEGIN."""
    # FastAPI's threadpool runs up to 40 sync requests; the default pool allows 15.
    engine_kwargs.setdefault("pool_size", 20)
    engine_kwargs.setdefault("max_overflow", 20)
    engine = create_engine(
        URL.create("sqlite", database=str(database_path)),  # safe for '?', '#', spaces
        connect_args={"timeout": busy_timeout_ms / 1000, "check_same_thread": False},
        **engine_kwargs,
    )

    @event.listens_for(engine, "connect")
    def _disable_driver_transactions(dbapi_connection, _record):
        dbapi_connection.isolation_level = None  # same behaviour on Python 3.11 and 3.12

    @event.listens_for(engine, "begin")
    def _emit_begin(connection):
        mode = connection.get_execution_options().get(BEGIN_MODE_OPTION, "DEFERRED")
        if mode not in ("DEFERRED", "IMMEDIATE"):
            raise ValueError(f"unsupported SQLite begin mode: {mode!r}")
        connection.exec_driver_sql(f"BEGIN {mode}")

    return engine


def enable_wal(engine: Engine) -> None:
    """Switch the database file to WAL. Persistent, so call once at initialization."""
    raw = engine.raw_connection()  # journal_mode cannot change inside a transaction
    try:
        mode = raw.cursor().execute("PRAGMA journal_mode=WAL").fetchone()[0]
    finally:
        raw.close()
    if mode != "wal":
        raise RuntimeError(f"could not enable WAL, journal_mode is {mode!r}")


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    # expire_on_commit=False: reading a committed object must not open a new transaction.
    return sessionmaker(engine, expire_on_commit=False)


def begin_immediate(session: Session) -> None:
    """Take SQLite's write lock now. Call before the Session's first use.

    Raises sqlalchemy.exc.OperationalError if the lock is not free within the
    busy timeout; the Session is rolled back and stays usable.
    """
    if session.in_transaction():
        raise RuntimeError("begin_immediate() must be called before the session is used")
    try:
        session.connection(execution_options={BEGIN_MODE_OPTION: "IMMEDIATE"})
    except BaseException:
        session.rollback()
        raise


def is_busy_error(exc: BaseException) -> bool:
    """True only for SQLITE_BUSY (5) or SQLITE_LOCKED (6), including extended codes."""
    original = getattr(exc, "orig", exc)
    code = getattr(original, "sqlite_errorcode", None)
    return isinstance(original, sqlite3.OperationalError) and code is not None and code & 0xFF in (5, 6)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Application engine, created on first use from the current settings."""
    settings = get_settings()
    return create_db_engine(settings.database_path, settings.busy_timeout_ms)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    return create_session_factory(get_engine())


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """One Session, rolled back unless committed, always closed."""
    session = factory()
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()  # also rolls back anything uncommitted


def get_db() -> Iterator[Session]:
    """FastAPI dependency using the process-wide engine."""
    yield from session_scope(get_session_factory())
