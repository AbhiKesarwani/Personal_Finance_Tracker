"""Every test uses its own temporary file-backed database."""

import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import PROJECT_ROOT
from app.db import session as db_session

INSERT = ("INSERT INTO transactions (description, amount, transaction_type, category, auto_tagged, timestamp) "
          "VALUES (?, ?, ?, ?, ?, ?)")


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch, tmp_path):
    """No test can reach the real runtime database by accident."""
    for name in ("FINTRACK_DUPLICATE_WINDOW_SECONDS", "FINTRACK_BUSY_TIMEOUT_MS", "FINTRACK_PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FINTRACK_DATABASE_PATH", str(tmp_path / "default.db"))
    db_session.get_engine.cache_clear()
    db_session.get_session_factory.cache_clear()
    yield
    if db_session.get_engine.cache_info().currsize:
        db_session.get_engine().dispose()
    db_session.get_engine.cache_clear()
    db_session.get_session_factory.cache_clear()


@pytest.fixture
def alembic_config():
    def build(path):
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        config.attributes["database_path"] = path
        return config
    return build


@pytest.fixture
def db_path(tmp_path, alembic_config):
    path = tmp_path / "test.db"
    command.upgrade(alembic_config(path), "head")
    return path


@pytest.fixture
def engine(db_path):
    engine = db_session.create_db_engine(db_path)
    db_session.enable_wal(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def factory(engine):
    return db_session.create_session_factory(engine)


def query(path, sql, params=()):
    with closing(sqlite3.connect(path)) as connection, connection:
        return connection.execute(sql, params).fetchall()
