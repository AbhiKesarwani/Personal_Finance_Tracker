"""EXPERIMENTAL SP-03: precision, storage constraints and aggregation."""

import math
import random
import sqlite3
from collections import defaultdict
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from common import Txn, init_db, make_engine, utc_now
from money_spike import (format_paise, from_real, parse_amount, signed_paise, to_real)

MAXP = 99_999_999_999
EXPR = "CAST(ROUND(amount * 100) AS INTEGER)"


@pytest.mark.parametrize("value,paise", [
    ("12.50", 1250), ("12.5", 1250), (12.5, 1250), (100, 10000), ("100", 10000),
    ("0.01", 1), (0.01, 1), ("999999999.99", MAXP), (999999999.99, MAXP),
])
def test_valid(value, paise):
    assert parse_amount(value) == paise


@pytest.mark.parametrize("value", [
    0, "0", "0.00", -5, "-5", -0.0, "12.345", 12.345, "1e2", " 7 ", "7 ", "12.50\n",
    True, False, None, [], "", "abc", "007", "+5", ".5", "5.", "1,000", "\u0661\u0662",
    "NaN", "Infinity", float("nan"), float("inf"), float("-inf"),
    "1000000000", 1000000000, 999999999.995, 1e300, 10**400,
])
def test_invalid(value):
    with pytest.raises(ValueError):
        parse_amount(value)


def test_json_float_limitation_is_real():
    """A JSON number is already a float before validation: excess digits can vanish."""
    import json
    assert parse_amount(json.loads("1.0000000000000000001")) == 100
    with pytest.raises(ValueError):
        parse_amount("1.0000000000000000001")


def test_format():
    assert [format_paise(p) for p in (0, 1, -5, 1250, -MAXP)] == [
        "0.00", "0.01", "-0.05", "12.50", "-999999999.99"]


def test_roundtrip_through_double_and_sqlite():
    rng = random.Random(20270101)
    values = list(range(1, 200_001)) + list(range(MAXP - 200_000, MAXP + 1))
    values += [rng.randint(1, MAXP) for _ in range(600_000)]
    values += [-v for v in values]
    assert all(from_real(to_real(v)) == v for v in values)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t(p INTEGER, amount REAL)")
    db.executemany("INSERT INTO t VALUES (?, ?)", ((v, to_real(v)) for v in values))
    assert db.execute(f"SELECT COUNT(*) FROM t WHERE {EXPR} != p").fetchone()[0] == 0
    print(f"\nround-tripped {len(values):,} signed values with 0 mismatches")


def test_why_round_is_required():
    db = sqlite3.connect(":memory:")
    assert db.execute("SELECT CAST(0.29 * 100 AS INTEGER)").fetchone()[0] == 28
    assert db.execute("SELECT CAST(ROUND(0.29 * 100) AS INTEGER)").fetchone()[0] == 29


def dataset():
    rng = random.Random(42)
    cats = {"income": ["Salary", "Refund", "Other"], "expense": ["Food", "Rent", "Transport", "Other"]}
    edges = [1, 2, 10, 20, 29, 57, 100, 1001, MAXP, MAXP - 1]
    out = []
    for i in range(20_000):
        kind = rng.choice(["income", "expense"])
        paise = edges[i % len(edges)] if i < 200 else rng.randint(1, rng.choice([999, 10**6, MAXP]))
        out.append((f"2026-{rng.randint(10, 12)}", rng.choice(cats[kind]), kind, signed_paise(paise, kind)))
    return out


def test_aggregation_matches_decimal_reference():
    data = dataset()
    reference = defaultdict(Decimal)
    python = defaultdict(int)
    floats = defaultdict(float)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t(month TEXT, category TEXT, kind TEXT, amount REAL)")
    for month, cat, kind, p in data:
        key = (month, cat, kind)
        reference[key] += Decimal(format_paise(p))
        python[key] += p
        floats[key] += to_real(p)
        db.execute("INSERT INTO t VALUES (?,?,?,?)", (month, cat, kind, to_real(p)))
    sql = {(m, c, k): total for m, c, k, total in db.execute(
        f"SELECT month, category, kind, SUM({EXPR}) FROM t GROUP BY 1,2,3")}
    expected = {k: int(v * 100) for k, v in reference.items()}
    assert python == expected
    assert sql == expected
    net = sum(p for *_, p in data)
    assert db.execute(f"SELECT SUM({EXPR}) FROM t").fetchone()[0] == net == int(sum(reference.values()) * 100)
    float_wrong = sum(Decimal(repr(floats[k])) != reference[k] for k in reference)
    real_sum = db.execute("SELECT SUM(amount) FROM t").fetchone()[0]
    print(f"\n{len(data):,} rows, {len(reference)} groups; paise and SQL mismatches: 0; "
          f"naive float group totals differing from Decimal: {float_wrong}")
    print(f"net Decimal={format_paise(net)}  SUM(amount) REAL={real_sum!r}  "
          f"naive python sum={sum(to_real(p) for *_, p in data)!r}")
    assert float_wrong > 0


def test_float_drift_minimal():
    assert 0.1 + 0.2 != 0.3
    assert sum([0.1] * 10) in (0.9999999999999999, 1.0)  # 3.12 sum() compensates


def safe_total(db) -> int:
    """SUM in SQL; on int64 overflow fall back to Python's unbounded integers."""
    try:
        return db.execute(f"SELECT COALESCE(SUM({EXPR}), 0) FROM t").fetchone()[0]
    except sqlite3.OperationalError as exc:
        if str(exc) != "integer overflow":
            raise
        return sum(p for (p,) in db.execute(f"SELECT {EXPR} FROM t"))


def test_integer_sum_overflow():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t(amount REAL)")
    db.executemany("INSERT INTO t VALUES (?)", [(9e16,), (9e16,)])
    with pytest.raises(sqlite3.OperationalError, match="integer overflow") as caught:
        db.execute(f"SELECT SUM({EXPR}) FROM t")  .fetchone()
    print(f"\n{caught.value} (errorcode={caught.value.sqlite_errorcode})")
    assert safe_total(db) == 2 * from_real(9e16)
    print("rows of maximum amount needed to overflow:", (2**63 - 1) // MAXP + 1)


def test_oversized_real_saturates_silently_without_upper_bound():
    db = sqlite3.connect(":memory:")
    assert db.execute("SELECT CAST(ROUND(1e30 * 100) AS INTEGER)").fetchone()[0] == 2**63 - 1
    assert math.isinf(db.execute("SELECT 9e999").fetchone()[0])


@pytest.mark.parametrize("amount,kind,accepted", [
    (10.0, "income", True), (-10.0, "expense", True), (999999999.99, "income", True),
    (10, "income", True), ("12.5", "income", True),      # REAL affinity converts first
    (-10.0, "income", False), (10.0, "expense", False), (0.0, "income", False),
    ("abc", "income", False), (b"1", "income", False),
    (float("nan"), "income", False), (float("inf"), "income", False),
    (float("-inf"), "expense", False), (1e12, "income", False), (10.0, "transfer", False),
])
def test_database_constraints(tmp_path, amount, kind, accepted):
    engine = make_engine(tmp_path / "c.db")
    init_db(engine)
    sql = ("INSERT INTO transactions(description, amount, transaction_type, timestamp) "
           "VALUES ('x', ?, ?, '2026-12-01 00:00:00')")
    raw = engine.raw_connection()
    try:
        if accepted:
            raw.cursor().execute(sql, (amount, kind))
            assert raw.cursor().execute("SELECT typeof(amount) FROM transactions").fetchone()[0] == "real"
        else:
            with pytest.raises(sqlite3.IntegrityError):
                raw.cursor().execute(sql, (amount, kind))
    finally:
        raw.close()
        engine.dispose()
