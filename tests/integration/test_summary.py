"""Group G: monthly summaries."""

import random
import shutil
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.core.categories import CATEGORIES
from app.core.config import SAMPLE_DATABASE_PATH
from app.core.errors import ValidationError
from app.db.session import create_db_engine
from app.services.summary import get_summary
from tests.conftest import INSERT, query
from tests.integration.test_seed import MONTHS


def add(path, kind, amount, category, when):
    signed = amount if kind == "income" else -amount
    query(path, INSERT, ("x", signed, kind, category, 1, when))


def add_many(path, rows):
    """(signed amount, type, category, timestamp) rows in one commit; per-row commits are slow."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executemany(INSERT, [("x", amount, kind, category, 1, when)
                                        for amount, kind, category, when in rows])


def summary(path, month=None):
    engine = create_db_engine(path)
    try:
        with Session(engine) as session:
            return asdict(get_summary(session, month))
    finally:
        engine.dispose()


def test_empty(db_path):
    assert summary(db_path) == {"months": ()}
    assert summary(db_path, "2026-12") == {"months": ()}
    with pytest.raises(ValidationError):
        summary(db_path, "2026-13")


def test_shape_grouping_and_negative_net(db_path):
    add(db_path, "expense", 20.0, "Food", "2026-12-02 00:00:00")
    add(db_path, "expense", 5.5, "Food", "2026-12-03 00:00:00")
    add(db_path, "expense", 100.0, "Other", "2026-12-03 00:00:00")
    add(db_path, "income", 40.0, "Other", "2026-12-04 00:00:00")
    add(db_path, "expense", 1.0, None, "2026-12-05 00:00:00")  # NULL joins expense Other
    expected = {"month": "2026-12", "total_income": "40.00", "total_expenses": "126.50",
                "net_balance": "-86.50", "categories": (
                    {"category": "Food", "transaction_type": "expense", "total": "25.50", "count": 2},
                    {"category": "Other", "transaction_type": "expense", "total": "101.00", "count": 2},
                    {"category": "Other", "transaction_type": "income", "total": "40.00", "count": 1})}
    assert summary(db_path) == summary(db_path, "2026-12") == {"months": (expected,)}


def test_boundaries_year_transition_and_order(db_path):
    add(db_path, "income", 1.0, "Salary", "2026-11-30 23:59:59")
    add(db_path, "expense", 2.0, "Food", "2026-12-01 00:00:00")
    add(db_path, "expense", 3.0, "Food", "2026-12-31 23:59:59")
    add(db_path, "income", 4.0, "Salary", "2027-01-01 00:00:00")
    months = summary(db_path)["months"]
    assert [(m["month"], m["total_income"], m["total_expenses"]) for m in months] == [
        ("2027-01", "4.00", "0.00"),      # income only
        ("2026-12", "0.00", "5.00"),      # expense only
        ("2026-11", "1.00", "0.00")]
    assert summary(db_path, "2026-12") == {"months": (months[1],)}


def test_decimal_reference_parity(db_path):
    rng = random.Random(9)
    reference = defaultdict(Decimal)
    rows = []
    for _ in range(1500):
        kind = rng.choice(["income", "expense"])
        category = rng.choice(CATEGORIES[kind])
        month = rng.choice(["2026-11", "2026-12", "2027-01"])
        text = f"{rng.randint(1, 10**8)}.{rng.randint(0, 99):02d}"
        signed = float(text) if kind == "income" else -float(text)
        rows.append((signed, kind, category, f"{month}-10 00:00:00"))
        reference[month, kind, category] += Decimal(text)
    add_many(db_path, rows)
    result = summary(db_path)
    actual = {(m["month"], c["transaction_type"], c["category"]): Decimal(c["total"])
              for m in result["months"] for c in m["categories"]}
    assert actual == reference
    for m in result["months"]:
        income = sum(v for (month, kind, _), v in reference.items() if month == m["month"] and kind == "income")
        spent = sum(v for (month, kind, _), v in reference.items() if month == m["month"] and kind == "expense")
        assert (m["total_income"], m["total_expenses"], m["net_balance"]) == (
            f"{income:.2f}", f"{spent:.2f}", f"{income - spent:.2f}")


def test_large_aggregate_is_exact(db_path):
    add_many(db_path, [(999999999.99, "income", "Salary", "2026-12-01 00:00:00")] * 1000)
    assert summary(db_path)["months"][0]["total_income"] == "999999999990.00"


def test_integer_overflow_falls_back_to_python(tmp_path):
    """Needs values the real schema forbids, so use a table without the constraints."""
    path = tmp_path / "overflow.db"
    query(path, "CREATE TABLE transactions (id INTEGER PRIMARY KEY, description TEXT, amount REAL, "
                "transaction_type TEXT, category TEXT, auto_tagged BOOLEAN, timestamp TIMESTAMP)")
    for _ in range(2):
        add(path, "income", 9e16, "Salary", "2026-12-01 00:00:00")
    month = summary(path)["months"][0]
    assert month["total_income"] == "180000000000000000.00"
    assert month["categories"][0]["count"] == 2


def test_sample_database(tmp_path):
    copy = tmp_path / "sample.db"
    shutil.copyfile(SAMPLE_DATABASE_PATH, copy)
    months = summary(copy)["months"]
    assert {m["month"]: (m["total_income"], m["total_expenses"], m["net_balance"]) for m in months} == {
        month: values[1:] for month, values in MONTHS.items()}
    assert sum(c["count"] for m in months for c in m["categories"]) == 51
