"""The generated, installed finance_sdk against the production app over real HTTP.

Needs a regular install first: python -m pip install ./finance_sdk
"""

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import PROJECT_ROOT
from app.main import create_app
from tests.api_support import running_server, settings_for
from tests.conftest import query

try:
    import finance_sdk
    from finance_sdk import ApiClient, Configuration, TransactionCreateRequest
    from finance_sdk.api.transactions_api import TransactionsApi
    from finance_sdk.exceptions import (ApiException, ConflictException, NotFoundException,
                                        ServiceException, UnprocessableEntityException)
    from finance_sdk.models.reclassify_request import ReclassifyRequest
except ImportError as exc:
    raise ImportError("finance_sdk is not installed: python -m pip install ./finance_sdk") from exc


@pytest.fixture
def sdk(db_path):
    app = create_app(settings_for(db_path, busy_timeout_ms=100))
    with running_server(app) as url, ApiClient(Configuration(host=url)) as client:
        yield TransactionsApi(client)


def new(description, amount, kind="expense"):
    return TransactionCreateRequest(description=description, amount=amount, transaction_type=kind)


def rejected(call, exception, status, code):
    with pytest.raises(exception) as caught:
        call()
    error = caught.value
    assert (error.status, error.data.code) == (status, code)
    assert json.loads(error.body) == error.data.to_dict()
    assert error.data.message
    return error


def test_installed_package_is_this_checkouts_sdk_and_keeps_the_default_host():
    installed = Path(finance_sdk.__file__).parent
    committed = PROJECT_ROOT / "finance_sdk" / "finance_sdk"
    assert installed != committed
    sources = {p.relative_to(committed) for p in committed.rglob("*.py")}
    assert sources == {p.relative_to(installed) for p in installed.rglob("*.py")}
    for name in sources:
        assert (installed / name).read_bytes() == (committed / name).read_bytes(), f"stale install: {name}"
    assert Configuration().host == "http://localhost:8000"


def test_create_list_summary_reclassify_delete(sdk, db_path):
    before = datetime.now(timezone.utc) - timedelta(seconds=2)
    ride = sdk.create_transaction_with_http_info(new("Uber ride", "350.25"))
    assert ride.status_code == 201
    ride = ride.data
    assert (ride.amount, ride.category, ride.auto_tagged) == ("350.25", "Transport", True)
    assert ride.id >= 1 and ride.timestamp.utcoffset() == timedelta(0) and ride.timestamp >= before
    assert query(db_path, "SELECT amount FROM transactions WHERE id = ?", (ride.id,)) == [(-350.25,)]
    pay = sdk.create_transaction(new("Monthly salary", "50000.00", "income"))
    assert (pay.amount, pay.category, pay.transaction_type) == ("50000.00", "Salary", "income")

    month = ride.timestamp.strftime("%Y-%m")
    ids = lambda **filters: [t.id for t in sdk.list_transactions(**filters)]
    assert ids() == [pay.id, ride.id]
    assert ids(month=month) == [pay.id, ride.id]
    assert ids(transaction_type="expense") == [ride.id]
    assert ids(category="Salary") == [pay.id]
    assert ids(month=month, transaction_type="expense", category="Transport") == [ride.id]
    assert ids(month="2000-01") == []

    for summary in (sdk.get_summary(), sdk.get_summary(month=month)):
        (totals,) = summary.months
        assert (totals.month, totals.total_income, totals.total_expenses, totals.net_balance) == (
            month, "50000.00", "350.25", "49649.75")
        assert Decimal(totals.total_income) - Decimal(totals.total_expenses) == Decimal(totals.net_balance)
        assert {(c.category, c.transaction_type, c.total, c.count) for c in totals.categories} == {
            ("Transport", "expense", "350.25", 1), ("Salary", "income", "50000.00", 1)}
    assert sdk.get_summary(month="2000-01").months == []

    moved = sdk.reclassify_transaction(ride.id, ReclassifyRequest(category="Travel"))
    assert (moved.category, moved.auto_tagged, moved.amount, moved.description, moved.timestamp) == (
        "Travel", False, "350.25", "Uber ride", ride.timestamp)
    categories = {c.category for c in sdk.get_summary().months[0].categories}
    assert categories == {"Travel", "Salary"}

    response = sdk.delete_transaction_with_http_info(ride.id)
    assert (response.status_code, response.data, response.raw_data) == (204, None, b"")
    assert sdk.delete_transaction(pay.id) is None
    assert sdk.list_transactions() == []
    assert sdk.get_summary().months == []


def test_money_stays_an_exact_string(sdk, db_path):
    values = ["0.01", "12.50", "999999999.99"]
    created = [sdk.create_transaction(new(f"Synthetic item {i}", value)) for i, value in enumerate(values)]
    assert [t.amount for t in created] == values
    assert {t.amount for t in sdk.list_transactions()} == set(values)
    totals = sdk.get_summary().months[0]
    expected = sum(map(Decimal, values))
    assert (totals.total_expenses, totals.net_balance) == (str(expected), str(-expected))
    paise = query(db_path, "SELECT SUM(CAST(ROUND(amount * 100) AS INTEGER)) FROM transactions")
    assert paise == [(-int(expected * 100),)]


def test_server_rejections_raise_typed_exceptions(sdk):
    first = sdk.create_transaction(new("Uber ride", "350.25"))
    conflict = rejected(lambda: sdk.create_transaction(new("Uber ride", "350.25")),
                        ConflictException, 409, "DUPLICATE_TRANSACTION")
    assert conflict.data.details == {"existing_id": first.id, "window_seconds": 60}

    travel = ReclassifyRequest(category="Travel")
    rejected(lambda: sdk.reclassify_transaction(999_999, travel),
             NotFoundException, 404, "TRANSACTION_NOT_FOUND")
    rejected(lambda: sdk.delete_transaction(999_999), NotFoundException, 404, "TRANSACTION_NOT_FOUND")

    unprocessable = UnprocessableEntityException
    rejected(lambda: sdk.reclassify_transaction(first.id, ReclassifyRequest(category="Nonsense")),
             unprocessable, 422, "INVALID_CATEGORY")
    rejected(lambda: sdk.reclassify_transaction(first.id, ReclassifyRequest(category="Salary")),
             unprocessable, 422, "INVALID_CATEGORY")
    rejected(lambda: sdk.list_transactions(category="Nonsense"), unprocessable, 422, "INVALID_CATEGORY")
    rejected(lambda: sdk.list_transactions(transaction_type="transfer"),
             unprocessable, 422, "INVALID_TRANSACTION_TYPE")
    rejected(lambda: sdk.list_transactions(month="2026-13"), unprocessable, 422, "INVALID_MONTH")
    rejected(lambda: sdk.get_summary(month="March"), unprocessable, 422, "INVALID_MONTH")
    rejected(lambda: sdk.create_transaction(new("Synthetic zero", "0.00")),
             unprocessable, 422, "INVALID_AMOUNT")
    rejected(lambda: sdk.create_transaction(new("Rent for March", "100.00", "income")),
             unprocessable, 422, "SEMANTIC_VALIDATION_ERROR")
    assert [t.id for t in sdk.list_transactions()] == [first.id]


@pytest.mark.parametrize("call", [
    lambda sdk: new("x", "-1.00"),
    lambda sdk: new("x", "12.345"),
    lambda sdk: new("x", 12.5),
    lambda sdk: new("x", "1.00", "transfer"),
    lambda sdk: new("", "1.00"),
    lambda sdk: sdk.delete_transaction(0),
], ids=["negative", "three-decimals", "float", "type", "empty-description", "id"])
def test_client_side_validation_fails_before_any_request(call):
    # Nothing listens on port 1: a request would raise a connection error instead.
    with ApiClient(Configuration(host="http://127.0.0.1:1")) as client:
        with pytest.raises(ValidationError) as caught:
            call(TransactionsApi(client))
    assert not isinstance(caught.value, ApiException)


def test_busy_database_is_a_service_exception(sdk, db_path):
    with closing(sqlite3.connect(db_path)) as blocker:
        blocker.execute("BEGIN IMMEDIATE")
        error = rejected(lambda: sdk.create_transaction(new("Uber ride", "350.25")),
                         ServiceException, 503, "DATABASE_BUSY")
        assert error.headers["Retry-After"] == "1"
        blocker.rollback()
    assert sdk.list_transactions() == []


def test_example_script_runs_and_removes_only_its_own_transactions(db_path):
    app = create_app(settings_for(db_path))
    with running_server(app) as url, ApiClient(Configuration(host=url)) as client:
        kept = TransactionsApi(client).create_transaction(new("Uber ride", "350.25"))
        for _ in range(2):  # a repeat run must not collide with the first
            result = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "examples" / "sdk_example.py"), "--host", url],
                capture_output=True, text=True, timeout=60)
            assert result.returncode == 0, result.stdout + result.stderr
            assert result.stdout.count("deleted #") == 2
        assert [t.id for t in TransactionsApi(client).list_transactions()] == [kept.id]
