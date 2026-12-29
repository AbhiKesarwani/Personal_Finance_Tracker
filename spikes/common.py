"""EXPERIMENTAL (Phase 01). Shared SQLite setup for the spikes. Not production code."""

import sqlite3
import unicodedata
from datetime import datetime, timedelta, timezone

from sqlalchemy import CheckConstraint, Index, create_engine, event, func, select, text
from sqlalchemy.dialects import sqlite
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.types import TypeDecorator

BEGIN_MODE = "sqlite_begin_mode"
WINDOW_SECONDS = 60


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class UtcTimestamp(TypeDecorator):
    """Aware UTC in Python; 'YYYY-MM-DD HH:MM:SS' in SQLite."""

    impl = sqlite.DATETIME(truncate_microseconds=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("naive datetime rejected; pass an aware UTC datetime")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    pass


class Txn(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    description: Mapped[str]
    amount: Mapped[float]
    transaction_type: Mapped[str]
    category: Mapped[str | None]
    auto_tagged: Mapped[bool] = mapped_column(default=True, server_default=text("1"))
    timestamp: Mapped[datetime] = mapped_column(
        UtcTimestamp, server_default=text("CURRENT_TIMESTAMP")
    )
    __table_args__ = (
        CheckConstraint("transaction_type IN ('income','expense')"),
        CheckConstraint("typeof(amount) = 'real'"),
        CheckConstraint(
            "(transaction_type = 'income' AND amount > 0) OR "
            "(transaction_type = 'expense' AND amount < 0)"
        ),
        # Upper bound is a PROPOSED amendment, see docs/decisions.md.
        CheckConstraint("abs(amount) <= 999999999.99"),
        Index("ix_transactions_timestamp", "timestamp"),
        {"sqlite_autoincrement": True},
    )


def make_engine(path, busy_timeout_ms: int = 5000, **engine_kwargs):
    """Explicit transaction control: the driver never issues BEGIN, we do."""
    engine = create_engine(
        f"sqlite:///{path}", connect_args={"timeout": busy_timeout_ms / 1000},
        **engine_kwargs,
    )

    @event.listens_for(engine, "connect")
    def _connect(dbapi_conn, _record):
        dbapi_conn.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin(conn):
        mode = conn.get_execution_options().get(BEGIN_MODE, "DEFERRED")
        conn.exec_driver_sql(f"BEGIN {mode}")

    return engine


def init_db(engine) -> None:
    """Spike-only schema creation (production uses Alembic). WAL persists in the file."""
    raw = engine.raw_connection()
    try:
        assert raw.cursor().execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    finally:
        raw.close()
    Base.metadata.create_all(engine)


def normalize_description(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = value.replace("\u2019", "'").replace("\u2018", "'")
    return " ".join(value.split())


def is_busy_error(exc: BaseException) -> bool:
    """True only for genuine SQLITE_BUSY (5) / SQLITE_LOCKED (6), incl. extended codes."""
    orig = getattr(exc, "orig", exc)
    code = getattr(orig, "sqlite_errorcode", None)
    return (
        isinstance(orig, sqlite3.OperationalError)
        and code is not None
        and (code & 0xFF) in (5, 6)
    )


def find_duplicate(session: Session, description, signed_paise, now,
                   window_seconds: int = WINDOW_SECONDS):
    """Duplicate iff 0 <= now - existing < window, same paise, same normalized text."""
    rows = session.scalars(
        select(Txn).where(
            Txn.timestamp > now - timedelta(seconds=window_seconds),
            Txn.timestamp <= now,
            func.cast(func.round(Txn.amount * 100), sqlite.INTEGER) == signed_paise,
        )
    )
    wanted = normalize_description(description)
    return next((r for r in rows if normalize_description(r.description) == wanted), None)


class Duplicate(Exception):
    pass


def create_atomic(engine, description, signed_paise, clock=utc_now,
                  after_lookup=None) -> int:
    with Session(engine) as session:  # closing an uncommitted session rolls back
        session.connection(execution_options={BEGIN_MODE: "IMMEDIATE"})
        now = clock()  # read AFTER the write lock is held
        if find_duplicate(session, description, signed_paise, now):
            raise Duplicate
        if after_lookup:
            after_lookup()
        row = Txn(
            description=description,
            amount=signed_paise / 100,
            transaction_type="income" if signed_paise > 0 else "expense",
            category="Other",
            timestamp=now,
        )
        session.add(row)
        session.commit()
        return row.id
