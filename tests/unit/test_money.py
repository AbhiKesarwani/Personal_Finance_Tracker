"""Group A: monetary rules."""

import random
import sqlite3
from decimal import Decimal

import pytest

from app.core.errors import ValidationError
from app.core.money import (apply_sign, format_paise, from_storage, parse_amount, to_storage)

MAXP = 99_999_999_999


@pytest.mark.parametrize("value,paise", [
    ("12.50", 1250), ("12", 1200), ("0.01", 1), ("999999999.99", MAXP), (12.5, 1250),
    (100, 10000), (0.01, 1), (999999999.99, MAXP), ("0.5", 50), (100.0, 10000),
])
def test_valid(value, paise):
    assert parse_amount(value) == paise


@pytest.mark.parametrize("value", [
    "007", "+5", ".5", "5.", "1e2", " 5 ", "5\n", "12.345", "", "-1", "0", "0.00", "1,000",
    "\u0661", "NaN", "Infinity", 0, -1, -0.0, 12.345, True, False, None, [], Decimal("1"),
    float("nan"), float("inf"), float("-inf"), "1000000000", 1000000000, 999999999.995,
    1e300, pytest.param(10**5000, id="5001-digit-int"), pytest.param("9" * 5000, id="5000-nines"),
])
def test_invalid(value):
    with pytest.raises(ValidationError) as caught:
        parse_amount(value)
    assert caught.value.code == "INVALID_AMOUNT"
    assert caught.value.details == {}  # nothing non-finite or raw is echoed


def test_json_number_precision_limit_is_known():
    assert parse_amount(float("1.0000000000000000001")) == 100
    with pytest.raises(ValidationError):
        parse_amount("1.0000000000000000001")


def test_sign_and_format():
    assert apply_sign(1250, "income") == 1250 and apply_sign(1250, "expense") == -1250
    assert [format_paise(p) for p in (0, 1, -5, 1250, -3136860, 10**15)] == [
        "0.00", "0.01", "-0.05", "12.50", "-31368.60", "10000000000000.00"]


def test_storage_round_trip_and_sql_parity():
    rng = random.Random(3)
    values = [1, -1, MAXP, -MAXP] + [rng.randint(-MAXP, MAXP) for _ in range(100_000)]
    assert all(from_storage(to_storage(v)) == v for v in values)
    db = sqlite3.connect(":memory:")
    for amount in (-12.345, 12.345, 0.125, -0.125, 0.29, 1.005):  # raw, sub-paisa writes
        assert from_storage(amount) == db.execute("SELECT CAST(ROUND(? * 100) AS INTEGER)", (amount,)).fetchone()[0]


def test_decimal_reference_parity():
    rng = random.Random(4)
    texts = [f"{rng.randint(1, 10**7)}.{rng.randint(0, 99):02d}" for _ in range(5000)]
    total = sum(from_storage(to_storage(parse_amount(t))) for t in texts)
    assert format_paise(total) == f"{sum(map(Decimal, texts)):.2f}"
