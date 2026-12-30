"""Group F: seed data, the loader's safety rules and the committed sample database."""

import hashlib
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from decimal import Decimal

import pytest

from app.core.config import PROJECT_ROOT, SAMPLE_DATABASE_PATH
from scripts import seed_database
from scripts.seed_database import SeedError, initialize
from tests.conftest import INSERT, query

PAISE = "CAST(ROUND(amount * 100) AS INTEGER)"
EXPENSE = {"Food", "Transport", "Travel", "Rent", "Utilities", "Shopping", "Entertainment",
           "Health", "Education", "Other"}
INCOME = {"Salary", "Business & Freelance", "Investment", "Rental Income", "Refund", "Other"}
MONTHS = {  # month: (rows, income, expenses, net)
    "2026-10": (16, "104750.75", "50568.50", "54182.25"),
    "2026-11": (17, "103299.00", "134667.60", "-31368.60"),
    "2026-12": (18, "139039.60", "37618.75", "101420.85"),
}


@pytest.fixture
def seeded(tmp_path):
    path = tmp_path / "new" / "finance.db"
    assert initialize(path) == 51
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path):
    with closing(sqlite3.connect(path)) as connection:
        return list(connection.iterdump())


def monthly_totals(path):
    """Summed with Decimal in Python, independently of the paise SQL."""
    totals = {}
    for month, amount in query(path, "SELECT substr(timestamp, 1, 7), amount FROM transactions"):
        rows, income, spent, net = totals.get(month, (0, Decimal(0), Decimal(0), Decimal(0)))
        value = Decimal(repr(amount))
        totals[month] = (rows + 1, income + max(value, 0), spent - min(value, 0), net + value)
    return {m: (r, *(f"{v:.2f}" for v in values)) for m, (r, *values) in totals.items()}


def test_new_database_is_migrated_seeded_and_wal(seeded):
    assert query(seeded, "SELECT COUNT(*) FROM transactions") == [(51,)]
    assert query(seeded, "SELECT version_num FROM alembic_version") == [("0001",)]
    assert query(seeded, "PRAGMA journal_mode") == [("wal",)]
    assert query(seeded, "PRAGMA integrity_check") == [("ok",)]
    assert [p.name for p in seeded.parent.iterdir()] == ["finance.db"]  # no temp or WAL files


def test_categories_directions_and_signs(seeded):
    pairs = set(query(seeded, "SELECT transaction_type, category FROM transactions"))
    assert {c for t, c in pairs if t == "expense"} == EXPENSE
    assert {c for t, c in pairs if t == "income"} == INCOME
    assert query(seeded, "SELECT COUNT(*) FROM transactions WHERE (transaction_type='income') != (amount>0)") == [(0,)]
    assert query(seeded, "SELECT id, category FROM transactions WHERE auto_tagged = 0") == [
        (15, "Travel"), (39, "Education"), (49, "Other")]
    assert query(seeded, "SELECT COUNT(*) FROM transactions WHERE timestamp NOT GLOB "
                         "'????-??-?? ??:??:??' OR datetime(timestamp) IS NOT timestamp") == [(0,)]


def test_monthly_totals(seeded):
    assert monthly_totals(seeded) == MONTHS
    sql = query(seeded, f"SELECT substr(timestamp,1,7), SUM({PAISE}) FROM transactions GROUP BY 1")
    assert dict(sql) == {m: int(Decimal(v[3]) * 100) for m, v in MONTHS.items()}
    assert Decimal(MONTHS["2026-11"][3]) < 0


def test_second_run_adds_nothing(seeded):
    before = dump(seeded)
    assert initialize(seeded) is None
    assert dump(seeded) == before


def test_user_data_is_not_overwritten(seeded):
    query(seeded, "DELETE FROM transactions")
    query(seeded, INSERT, ("mine", -1.0, "expense", "Food", 1, "2026-12-30 00:00:00"))
    assert initialize(seeded) is None
    assert query(seeded, "SELECT description FROM transactions") == [("mine",)]


def test_emptied_database_is_not_reseeded(seeded):
    query(seeded, "DELETE FROM transactions")
    assert initialize(seeded) is None
    assert query(seeded, "SELECT COUNT(*) FROM transactions") == [(0,)]


def test_migrated_but_unseeded_database_is_not_seeded(db_path):
    assert initialize(db_path) is None
    assert query(db_path, "SELECT COUNT(*) FROM transactions") == [(0,)]


@pytest.mark.parametrize("make,error", [
    (lambda p: p.touch(), SeedError),                                  # empty file
    (lambda p: query(p, "CREATE TABLE notes (x)"), SeedError),         # someone else's database
    (lambda p: p.write_bytes(b"not a database" * 100), sqlite3.DatabaseError),
])
def test_unknown_existing_files_are_untouched(tmp_path, make, error):
    path = tmp_path / "other.db"
    make(path)
    before = digest(path)
    with pytest.raises(error):
        initialize(path)
    assert digest(path) == before


def test_leftover_wal_file_blocks_creation(tmp_path):
    (tmp_path / "gone.db-wal").write_bytes(b"x")
    with pytest.raises(SeedError, match="leftover"):
        initialize(tmp_path / "gone.db")
    assert not (tmp_path / "gone.db").exists()


@pytest.mark.parametrize("sql", [
    "INSERT INTO transactions (description, amount, transaction_type) VALUES ('a', -1, 'expense'), ('b', 1, 'expense')",
    "INSERT INTO transactions (id, description, amount, transaction_type) VALUES (1,'a',-1,'expense'), (1,'b',-1,'expense')",
    "DELETE FROM transactions; DELETE FROM transactions;",
])
def test_failed_seed_leaves_no_database(tmp_path, sql):
    seed = tmp_path / "bad.sql"
    seed.write_text(sql)
    with pytest.raises(Exception):
        initialize(tmp_path / "out" / "finance.db", seed_file=seed)
    assert list((tmp_path / "out").iterdir()) == []


def test_file_appearing_during_initialization_is_not_replaced(tmp_path, monkeypatch):
    path = tmp_path / "race.db"
    real = seed_database.load_seed

    def load_then_intrude(*args):
        rows = real(*args)
        path.write_bytes(b"someone else")
        return rows

    monkeypatch.setattr(seed_database, "load_seed", load_then_intrude)
    with pytest.raises(SeedError, match="appeared"):
        initialize(path)
    assert path.read_bytes() == b"someone else"


def test_seed_sql_cannot_be_applied_twice_by_hand(seeded):
    with closing(sqlite3.connect(seeded)) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="transactions.id"):
            connection.execute((PROJECT_ROOT / "seed_data.sql").read_text())


def run_script(cwd, *args):
    return subprocess.run([sys.executable, "-B", str(PROJECT_ROOT / "scripts" / "seed_database.py"), *args],
                          cwd=cwd, capture_output=True, text=True, timeout=60)


def test_command_line(tmp_path):
    target = tmp_path / "cli.db"
    first = run_script(tmp_path, "--database", str(target))
    assert first.returncode == 0 and "51 sample transactions" in first.stdout, first.stderr
    again = run_script(tmp_path, "--runtime")           # configured path is the test's default.db
    assert again.returncode == 0 and (tmp_path / "default.db").exists(), again.stderr
    assert "no seed data added" in run_script(tmp_path, "--database", str(target)).stdout
    assert run_script(tmp_path).returncode == 2          # a target must be chosen
    assert run_script(tmp_path, "--runtime", "--overwrite").returncode == 2
    assert run_script(tmp_path, "--database", str(SAMPLE_DATABASE_PATH)).returncode == 1
    (tmp_path / "empty.db").touch()
    failed = run_script(tmp_path, "--database", str(tmp_path / "empty.db"))
    assert failed.returncode == 1 and failed.stderr.startswith("ERROR:")


# --- the committed sample database ---

def test_sample_database(tmp_path):
    original = digest(SAMPLE_DATABASE_PATH)
    copy = tmp_path / "copy.db"
    shutil.copyfile(SAMPLE_DATABASE_PATH, copy)          # a single file is enough
    assert query(copy, "PRAGMA integrity_check") == [("ok",)]
    assert query(copy, "PRAGMA journal_mode") == [("delete",)]
    assert query(copy, "SELECT version_num FROM alembic_version") == [("0001",)]
    assert query(copy, "SELECT COUNT(*) FROM transactions") == [(51,)]
    assert monthly_totals(copy) == MONTHS
    assert not list(SAMPLE_DATABASE_PATH.parent.glob("sample_finance.db-*"))
    assert digest(SAMPLE_DATABASE_PATH) == original


def test_sample_database_matches_a_fresh_build(tmp_path):
    fresh = tmp_path / "fresh.db"
    initialize(fresh, portable=True)
    assert dump(fresh) == dump(SAMPLE_DATABASE_PATH)
