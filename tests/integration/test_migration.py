"""Group B: the migration and the model describe the same schema."""

import os
import re
import sqlite3
import subprocess
import sys

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

import app.db.autogenerate  # noqa: F401
from app.core.config import PROJECT_ROOT
from app.db.models import CHECK_CONSTRAINTS, Base
from app.db.session import create_db_engine
from tests.conftest import query

COLUMNS = [  # name, type, notnull, default, pk
    ("id", "INTEGER", 0, None, 1),
    ("description", "TEXT", 1, None, 0),
    ("amount", "REAL", 1, None, 0),
    ("transaction_type", "TEXT", 1, None, 0),
    ("category", "TEXT", 0, None, 0),
    ("auto_tagged", "BOOLEAN", 1, "1", 0),
    ("timestamp", "TIMESTAMP", 0, "CURRENT_TIMESTAMP", 0),
]


def describe(path):
    sql = query(path, "SELECT sql FROM sqlite_master WHERE name='transactions'")[0][0]
    checks = dict(re.findall(r"CONSTRAINT (\w+) CHECK \((.*)\),?\s*$", sql, re.MULTILINE))
    return {
        "columns": [r[1:] for r in query(path, "PRAGMA table_info(transactions)")],
        "checks": {name: body for name, body in checks.items()},
        "autoincrement": "AUTOINCREMENT" in sql,
        "indexes": [(r[1], [c[2] for c in query(path, f"PRAGMA index_info({r[1]})")])
                    for r in query(path, "PRAGMA index_list(transactions)")],
    }


def test_fresh_upgrade_schema(db_path):
    schema = describe(db_path)
    assert schema["columns"] == COLUMNS
    assert schema["checks"] == CHECK_CONSTRAINTS
    assert schema["autoincrement"]
    assert schema["indexes"] == [("ix_transactions_timestamp", ["timestamp"])]
    assert query(db_path, "SELECT version_num FROM alembic_version") == [("0001",)]
    tables = {r[0] for r in query(db_path, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"transactions", "alembic_version", "sqlite_sequence"}
    assert query(db_path, "PRAGMA integrity_check") == [("ok",)]


def test_model_ddl_matches_migration(db_path, tmp_path):
    """`alembic check` ignores CHECK constraints and AUTOINCREMENT, so compare directly."""
    engine = create_db_engine(tmp_path / "from_model.db")
    Base.metadata.create_all(engine)
    engine.dispose()
    model, migrated = describe(tmp_path / "from_model.db"), describe(db_path)
    # One intended difference: the ORM spells out NOT NULL on the rowid primary key.
    assert model["columns"][0] == ("id", "INTEGER", 1, None, 1)
    model["columns"][0] = COLUMNS[0]
    assert model == migrated


def test_no_metadata_drift(db_path, alembic_config):
    command.check(alembic_config(db_path))  # raises if autogenerate would change anything
    engine = create_db_engine(db_path)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True,
                                                              "compare_server_default": True})
        assert compare_metadata(context, Base.metadata) == []
    engine.dispose()


def test_real_drift_is_still_detected(db_path, alembic_config):
    query(db_path, "DROP INDEX ix_transactions_timestamp")
    with pytest.raises(Exception, match="add_index"):
        command.check(alembic_config(db_path))


def test_alembic_check_does_not_see_check_constraints(tmp_path, db_path, alembic_config):
    """Why test_model_ddl_matches_migration and the constraint tests exist."""
    sql = query(db_path, "SELECT sql FROM sqlite_master WHERE name='transactions'")[0][0]
    weakened = tmp_path / "weakened.db"
    command.upgrade(alembic_config(weakened), "head")
    query(weakened, "DROP TABLE transactions")
    query(weakened, sql.replace("CHECK (typeof(amount) = 'real')", "CHECK (1)"))
    query(weakened, "CREATE INDEX ix_transactions_timestamp ON transactions (timestamp)")
    command.check(alembic_config(weakened))  # passes despite the missing constraint


def test_downgrade_and_upgrade_again(db_path, alembic_config):
    before = describe(db_path)
    command.downgrade(alembic_config(db_path), "base")
    assert query(db_path, "SELECT name FROM sqlite_master WHERE name LIKE '%transactions%'") == []
    assert query(db_path, "SELECT * FROM alembic_version") == []
    command.upgrade(alembic_config(db_path), "head")
    assert describe(db_path) == before


def test_failed_migration_leaves_nothing_behind(tmp_path, alembic_config):
    path = tmp_path / "foreign.db"
    query(path, "CREATE TABLE transactions (other TEXT)")
    with pytest.raises(Exception, match="already exists"):
        command.upgrade(alembic_config(path), "head")
    assert query(path, "SELECT name FROM sqlite_master WHERE type='table'") == [("transactions",)]


def cli(tmp_path, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(PROJECT_ROOT / "alembic.ini"), *args],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)


def test_command_line_from_another_directory(tmp_path):
    db = f"db={tmp_path / 'cli.db'}"
    for step in ("upgrade head", "current", "check", "downgrade base", "upgrade head"):
        result = cli(tmp_path, "-x", db, *step.split())
        assert result.returncode == 0, result.stderr
    assert "0001 (head)" in cli(tmp_path, "-x", db, "current").stdout


def test_current_and_check_work_while_a_writer_holds_the_lock(db_path, engine, tmp_path):
    holder = sqlite3.connect(db_path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        for step in ("current", "check"):
            result = cli(tmp_path, "-x", f"db={db_path}", step)
            assert result.returncode == 0, result.stderr
    finally:
        holder.close()


def test_environment_variable_selects_database(tmp_path, alembic_config):
    config = alembic_config(None)
    command.upgrade(config, "head")  # conftest points FINTRACK_DATABASE_PATH here
    assert (tmp_path / "default.db").exists()
