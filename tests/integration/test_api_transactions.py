"""The five transaction endpoints against the real application."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.api_support import BOOKS, settings_for
from tests.conftest import query


@pytest.fixture
def now():
    return [datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)]


@pytest.fixture
def client(db_path, now):
    with TestClient(create_app(settings_for(db_path), clock=lambda: now[0])) as client:
        yield client


def create(client, description="Uber ride", amount="350.25", kind="expense", **extra):
    return client.post("/transactions/", json={
        "description": description, "amount": amount, "transaction_type": kind, **extra})


def failed(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"code", "message", "details"} and body["code"] == code, body
    return body


def test_create_expense_and_income(client, db_path):
    response = create(client, "  Uber ride ")
    assert response.status_code == 201
    assert response.json() == {
        "id": 1, "description": "Uber ride", "amount": "350.25", "transaction_type": "expense",
        "category": "Transport", "auto_tagged": True, "timestamp": "2026-12-15T10:00:00Z"}
    income = create(client, "Monthly salary", 50000, "income").json()
    assert (income["amount"], income["category"], income["auto_tagged"]) == ("50000.00", "Salary", True)
    assert create(client, "Tea", 12.5).json()["amount"] == "12.50"
    assert query(db_path, "SELECT amount FROM transactions ORDER BY id") == [(-350.25,), (50000.0,), (-12.5,)]


def test_json_number_precision_limit(client):
    response = client.post("/transactions/", headers={"content-type": "application/json"},
                           content=b'{"description":"x","amount":1.0000000000000000001,"transaction_type":"expense"}')
    assert response.status_code == 201 and response.json()["amount"] == "1.00"
    failed(create(client, "y", "1.0000000000000000001"), 422, "INVALID_AMOUNT")


@pytest.mark.parametrize("changes,code", [
    ({"description": "   "}, "INVALID_DESCRIPTION"), ({"description": "x" * 256}, "INVALID_DESCRIPTION"),
    ({"description": 5}, "INVALID_DESCRIPTION"), ({"transaction_type": "transfer"}, "INVALID_TRANSACTION_TYPE"),
    ({"amount": "007"}, "INVALID_AMOUNT"), ({"amount": 0}, "INVALID_AMOUNT"),
    ({"amount": -5}, "INVALID_AMOUNT"), ({"amount": 12.345}, "INVALID_AMOUNT"),
    ({"amount": "1e2"}, "INVALID_AMOUNT"), ({"amount": " 5 "}, "INVALID_AMOUNT"),
    ({"amount": "1000000000"}, "INVALID_AMOUNT"), ({"amount": None}, "INVALID_AMOUNT"),
    ({"amount": [1]}, "INVALID_AMOUNT"), ({"id": 7}, "INVALID_INPUT"), ({"category": "Food"}, "INVALID_INPUT"),
    ({"timestamp": "2020-01-01T00:00:00Z"}, "INVALID_INPUT"), ({"auto_tagged": False}, "INVALID_INPUT"),
    ({"amount": "x", "description": ""}, "INVALID_INPUT"),
])
def test_create_validation(client, db_path, changes, code):
    failed(client.post("/transactions/", json={**BOOKS, **changes}), 422, code)
    assert query(db_path, "SELECT COUNT(*) FROM transactions") == [(0,)]


def test_description_limit_applies_after_trimming(client):
    assert create(client, "   " + "x" * 255 + "   ").status_code == 201


def test_missing_fields(client):
    body = failed(client.post("/transactions/", json={}), 422, "INVALID_INPUT")
    assert {e["field"] for e in body["details"]["errors"]} == {
        "body.description", "body.amount", "body.transaction_type"}


def test_semantic_rule(client):
    failed(create(client, "Rent", "5", "income"), 422, "SEMANTIC_VALIDATION_ERROR")
    assert create(client, "Rent reimbursement", "5", "income").json()["category"] == "Refund"
    assert create(client, "Flatmate rent share", "6", "income").status_code == 201


def test_duplicate(client, now):
    first = create(client).json()
    now[0] += timedelta(seconds=59)
    body = failed(create(client, "  UBER  RIDE "), 409, "DUPLICATE_TRANSACTION")
    assert body["details"] == {"existing_id": first["id"], "window_seconds": 60}
    now[0] += timedelta(seconds=1)
    assert create(client).status_code == 201


def seed(client, now):
    for when, description, amount, kind in (
            ((2026, 11, 30, 23, 59, 59), "Laptop", "900.10", "expense"),
            ((2026, 12, 1, 0, 0, 0), "McDonald's", "100.20", "expense"),
            ((2026, 12, 5, 9, 0, 0), "Salary", "500.00", "income"),
            ((2026, 12, 5, 9, 0, 0), "Gift", "3.00", "income"),
            ((2026, 12, 6, 9, 0, 0), "Gift", "1.00", "expense")):
        now[0] = datetime(*when, tzinfo=timezone.utc)
        assert create(client, description, amount, kind).status_code == 201


def test_list_and_filters(client, now):
    assert client.get("/transactions/").json() == []
    seed(client, now)

    def ids(**params):
        response = client.get("/transactions/", params=params)
        assert response.status_code == 200, response.text
        return [t["id"] for t in response.json()]

    assert ids() == [5, 4, 3, 2, 1]
    assert ids(month="2026-11") == [1] and ids(month="2026-12") == [5, 4, 3, 2]
    assert ids(transaction_type="income") == [4, 3]
    assert ids(category="Other") == [5, 4]
    assert ids(category="Other", transaction_type="income", month="2026-12") == [4]
    failed(client.get("/transactions/?category=Food&transaction_type=income"), 422, "INVALID_CATEGORY")
    failed(client.get("/transactions/?category=Nope"), 422, "INVALID_CATEGORY")
    failed(client.get("/transactions/?category="), 422, "INVALID_CATEGORY")
    failed(client.get("/transactions/?transaction_type=both"), 422, "INVALID_TRANSACTION_TYPE")
    for month in ("2026-13", "0000-01", "2026-1", "2026-12%0A"):
        failed(client.get(f"/transactions/?month={month}"), 422, "INVALID_MONTH")


def test_summary(client, now):
    assert client.get("/transactions/summary").json() == {"months": []}
    assert client.get("/transactions/summary?month=2026-12").json() == {"months": []}
    failed(client.get("/transactions/summary?month=2026-00"), 422, "INVALID_MONTH")
    seed(client, now)
    both = client.get("/transactions/summary").json()["months"]
    december = client.get("/transactions/summary?month=2026-12").json()["months"]
    assert [m["month"] for m in both] == ["2026-12", "2026-11"] and december == both[:1]
    assert december[0] == {
        "month": "2026-12", "total_income": "503.00", "total_expenses": "101.20", "net_balance": "401.80",
        "categories": [
            {"category": "Food", "transaction_type": "expense", "total": "100.20", "count": 1},
            {"category": "Other", "transaction_type": "expense", "total": "1.00", "count": 1},
            {"category": "Other", "transaction_type": "income", "total": "3.00", "count": 1},
            {"category": "Salary", "transaction_type": "income", "total": "500.00", "count": 1}]}
    assert both[1]["net_balance"] == "-900.10"


def test_reclassify(client):
    original = create(client).json()
    response = client.patch("/transactions/1/reclassify", json={"category": "Travel"})
    assert response.status_code == 200
    assert response.json() == {**original, "category": "Travel", "auto_tagged": False}
    assert client.get("/transactions/summary").json()["months"][0]["categories"][0]["category"] == "Travel"
    create(client, "McDonald's")
    assert client.patch("/transactions/2/reclassify", json={"category": "Food"}).json()["auto_tagged"] is False


@pytest.mark.parametrize("body,code", [
    ({"category": "Salary"}, "INVALID_CATEGORY"), ({"category": "travel"}, "INVALID_CATEGORY"),
    ({}, "INVALID_CATEGORY"), ({"category": "Travel", "auto_tagged": True}, "INVALID_INPUT")])
def test_reclassify_validation(client, body, code):
    original = create(client).json()
    failed(client.patch("/transactions/1/reclassify", json=body), 422, code)
    assert client.get("/transactions/").json() == [original]


def test_delete(client):
    create(client)
    keep = create(client, "McDonald's", "10").json()
    response = client.delete("/transactions/1")
    assert response.status_code == 204 and response.content == b""
    assert client.get("/transactions/").json() == [keep]
    assert client.get("/transactions/summary").json()["months"][0]["total_expenses"] == "10.00"
    body = failed(client.delete("/transactions/1"), 404, "TRANSACTION_NOT_FOUND")
    assert body["details"] == {"id": 1}
    failed(client.patch("/transactions/1/reclassify", json={"category": "Food"}), 404, "TRANSACTION_NOT_FOUND")


@pytest.mark.parametrize("identifier", ["0", "-1", "abc", "1.5", "9223372036854775808", "9" * 40])
def test_invalid_ids(client, identifier):
    failed(client.delete(f"/transactions/{identifier}"), 422, "INVALID_INPUT")


def test_unknown_route_and_method(client):
    failed(client.get("/nope"), 404, "NOT_FOUND")
    response = client.get("/transactions/1")  # no public get-by-id
    failed(response, 405, "METHOD_NOT_ALLOWED")
    assert "allow" in response.headers
