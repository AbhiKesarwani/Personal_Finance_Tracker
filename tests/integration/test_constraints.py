"""Group C: the database rejects bad rows without any application validation (raw SQL)."""

import sqlite3

import pytest

from tests.conftest import INSERT, query

VALID = {"description": "x", "amount": -10.0, "transaction_type": "expense",
         "category": "Food", "auto_tagged": 1, "timestamp": "2026-12-01 00:00:00"}


def insert(path, **changes):
    query(path, INSERT, tuple({**VALID, **changes}.values()))


@pytest.mark.parametrize("amount,kind", [
    (10.0, "income"), (-10.0, "expense"), (0.01, "income"), (-0.01, "expense"),
    (999999999.99, "income"), (-999999999.99, "expense"),
])
def test_valid_rows(db_path, amount, kind):
    insert(db_path, amount=amount, transaction_type=kind)
    assert query(db_path, "SELECT amount, typeof(amount) FROM transactions") == [(amount, "real")]


@pytest.mark.parametrize("changes,failure", [
    ({"amount": 0.0, "transaction_type": "income"}, "ck_transactions_income_positive"),
    ({"amount": 0.0}, "ck_transactions_expense_negative"),
    ({"amount": -0.0, "transaction_type": "income"}, "ck_transactions_income_positive"),
    ({"amount": -5.0, "transaction_type": "income"}, "ck_transactions_income_positive"),
    ({"amount": 5.0}, "ck_transactions_expense_negative"),
    ({"transaction_type": "transfer"}, "ck_transactions_type_valid"),
    ({"transaction_type": "Expense"}, "ck_transactions_type_valid"),
    ({"description": None}, "NOT NULL constraint failed: transactions.description"),
    ({"amount": None}, "NOT NULL constraint failed: transactions.amount"),
    ({"transaction_type": None}, "NOT NULL constraint failed: transactions.transaction_type"),
    ({"auto_tagged": None}, "NOT NULL constraint failed: transactions.auto_tagged"),
    ({"amount": float("nan")}, "NOT NULL constraint failed: transactions.amount"),  # NaN binds as NULL
    ({"amount": float("inf"), "transaction_type": "income"}, "ck_transactions_amount_range"),
    ({"amount": float("-inf")}, "ck_transactions_amount_range"),
    ({"amount": 1000000000.0, "transaction_type": "income"}, "ck_transactions_amount_range"),
    ({"amount": -1000000000.0}, "ck_transactions_amount_range"),
    ({"amount": "abc", "transaction_type": "income"}, "ck_transactions_amount_"),
    ({"amount": b"10", "transaction_type": "income"}, "ck_transactions_amount_"),
    ({"auto_tagged": 2}, "ck_transactions_auto_tagged_bool"),
    ({"auto_tagged": "true"}, "ck_transactions_auto_tagged_bool"),
])
def test_rejected_rows(db_path, changes, failure):
    with pytest.raises(sqlite3.IntegrityError, match=failure):
        insert(db_path, **changes)
    assert query(db_path, "SELECT COUNT(*) FROM transactions") == [(0,)]


def test_update_is_constrained_too(db_path):
    insert(db_path)
    with pytest.raises(sqlite3.IntegrityError, match="ck_transactions_expense_negative"):
        query(db_path, "UPDATE transactions SET amount = 10")


def test_documented_limits_of_database_checks(db_path):
    """Application validation is still required: these are accepted by the schema."""
    insert(db_path, amount="-12.50")          # affinity converts text to REAL before the check
    insert(db_path, amount=-12)               # and integers
    insert(db_path, amount=-12.345)           # decimal places are not constrained
    insert(db_path, description="", category=None)
    insert(db_path, timestamp=None)
    insert(db_path, timestamp="not a time")
    assert query(db_path, "SELECT COUNT(*) FROM transactions WHERE typeof(amount)='real'") == [(6,)]


def test_ids_are_never_reused(db_path):
    insert(db_path)
    query(db_path, "DELETE FROM transactions")
    insert(db_path)
    assert query(db_path, "SELECT id FROM transactions") == [(2,)]
