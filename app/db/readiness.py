"""Check that the database was initialized and migrated. Read-only: creates nothing."""

import sqlite3
from contextlib import closing
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from app.core.config import PROJECT_ROOT

SETUP_HINT = "Run: python scripts/seed_database.py --runtime"


class DatabaseNotReadyError(RuntimeError):
    pass


def expected_revision() -> str:
    return ScriptDirectory.from_config(Config(str(PROJECT_ROOT / "alembic.ini"))).get_current_head()


def check_database(path: Path) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise DatabaseNotReadyError(f"Database {path} does not exist or is empty. {SETUP_HINT}")
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
            revisions = [r[0] for r in connection.execute("SELECT version_num FROM alembic_version")]
            connection.execute("SELECT 1 FROM transactions LIMIT 1")
    except sqlite3.Error as exc:
        raise DatabaseNotReadyError(f"Database {path} is not initialized ({exc}). {SETUP_HINT}") from exc
    if revisions != [expected_revision()]:
        raise DatabaseNotReadyError(
            f"Database {path} is at revision {revisions}, expected {expected_revision()}. {SETUP_HINT}")
