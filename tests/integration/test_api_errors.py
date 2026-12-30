"""Hostile input, database failures and unexpected errors."""

import logging
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.transactions import TransactionService
from tests.api_support import BOOKS, settings_for
from tests.conftest import query


@pytest.fixture
def client(db_path):
    with TestClient(create_app(settings_for(db_path, busy_timeout_ms=150))) as client:
        yield client


def body(amount: str, description: str = '"x"') -> bytes:
    return f'{{"description":{description},"amount":{amount},"transaction_type":"expense"}}'.encode()


HOSTILE = {
    "NaN": body("NaN"), "Infinity": body("Infinity"), "-Infinity": body("-Infinity"),
    "1e400": body("1e400"), "true": body("true"), "false": body("false"),
    "string NaN": body('"NaN"'), "string Infinity": body('"Infinity"'), "string -inf": body('"-inf"'),
    "huge float": body("1e300"), "400 digits": body("1" + "0" * 400), "5001 digits": body("1" + "0" * 5000),
    "NaN description": body('"1"', "NaN"), "surrogate": body('"1"', '"\\ud800"'),
    "surrogate key": b'{"\\ud800": 1}', "surrogate type": b'{"description":"x","amount":"1","transaction_type":"\\ud800"}',
    "huge key": b'{"' + b"k" * 100_000 + b'": 1}',
    "many keys": b"{" + b",".join(b'"k%d":NaN' % i for i in range(5000)) + b"}",
    "broken": b'{"description":', "empty": b"", "bare NaN": b"NaN", "array": b"[1,2]",
    "not UTF-8": b"\xff\xfe\x00", "deep": b"[" * 100_000,
}


@pytest.mark.parametrize("name", HOSTILE)
def test_hostile_bodies_get_a_safe_422(client, db_path, name):
    for method, path in (("POST", "/transactions/"), ("PATCH", "/transactions/1/reclassify")):
        response = client.request(method, path, content=HOSTILE[name],
                                  headers={"content-type": "application/json"})
        assert response.status_code == 422, (name, response.status_code, response.text[:200])
        assert set(response.json()) == {"code", "message", "details"}
        assert len(response.content) < 4000, "errors must not grow with the input"
    assert query(db_path, "SELECT COUNT(*) FROM transactions") == [(0,)]


def test_input_is_not_echoed(client):
    secret = "very-private-marker"
    response = client.post("/transactions/", json={**BOOKS, "amount": secret, "transaction_type": secret})
    assert response.status_code == 422 and secret not in response.text


def test_form_body_is_rejected(client):
    assert client.post("/transactions/", data=BOOKS).status_code == 422


@pytest.mark.parametrize("method,path,payload", [
    ("POST", "/transactions/", BOOKS),
    ("PATCH", "/transactions/1/reclassify", {"category": "Travel"}),
    ("DELETE", "/transactions/1", None)])
def test_busy_is_503_with_retry_after(client, db_path, method, path, payload):
    holder = sqlite3.connect(db_path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        response = client.request(method, path, json=payload,
                                  headers={"Origin": "http://localhost:5173"})
    finally:
        holder.close()
    assert response.status_code == 503 and response.json()["code"] == "DATABASE_BUSY"
    assert response.headers["retry-after"] == "1"
    assert response.headers["access-control-expose-headers"] == "Retry-After"
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("failure", [
    RuntimeError("secret-description SELECT /home/private"),
    sqlite3.OperationalError("disk I/O error")])
def test_unexpected_errors_are_sanitized(client, monkeypatch, caplog, failure):
    def explode(*args, **kwargs):
        raise failure

    monkeypatch.setattr(TransactionService, "create_transaction", explode)
    with caplog.at_level(logging.ERROR, logger="fintrack"):
        response = client.post("/transactions/", json=BOOKS, headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 500
    assert response.json() == {"code": "INTERNAL_ERROR", "message": "Unexpected internal error", "details": {}}
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert type(failure).__name__ in caplog.text
    assert str(failure) not in caplog.text and "Uber" not in caplog.text


def test_real_database_error_is_500_not_503(client, db_path):
    query(db_path, "DROP TABLE transactions")
    response = client.get("/transactions/")
    assert response.status_code == 500 and response.json()["code"] == "INTERNAL_ERROR"
    assert "no such table" not in response.text
