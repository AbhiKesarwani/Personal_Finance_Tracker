"""Startup, readiness, health, documentation pages, CORS and the OpenAPI contract."""

import json
import os
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.db.readiness import DatabaseNotReadyError
from app.main import create_app
from scripts.export_openapi import render
from tests.api_support import BOOKS, settings_for
from tests.conftest import query


@pytest.fixture
def client(db_path):
    with TestClient(create_app(settings_for(db_path))) as client:
        yield client


def test_import_creates_nothing(tmp_path):
    env = dict(os.environ, FINTRACK_DATABASE_PATH=str(tmp_path / "no" / "x.db"),
               PYTHONPATH=str(PROJECT_ROOT), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, "-c", "import app.main"], cwd=tmp_path, env=env, check=True)
    assert list(tmp_path.iterdir()) == []


def test_lifespan_enables_wal_and_disposes(db_path):
    assert query(db_path, "PRAGMA journal_mode") == [("delete",)]
    app = create_app(settings_for(db_path))
    with TestClient(app) as client:
        assert query(db_path, "PRAGMA journal_mode") == [("wal",)]
        for _ in range(3):
            client.get("/transactions/")
            client.post("/transactions/", json={})
            client.delete("/transactions/99")
        assert app.state.engine.pool.checkedout() == 0
        pool = app.state.engine.pool
    assert pool.checkedin() == 0  # disposed
    assert query(db_path, "SELECT COUNT(*) FROM transactions") == [(0,)]  # never seeds


@pytest.mark.parametrize("prepare,message", [
    (lambda p: None, "does not exist"),
    (lambda p: p.touch(), "empty"),
    (lambda p: query(p, "CREATE TABLE other (x)"), "not initialized"),
])
def test_unready_database_fails_with_instructions(tmp_path, prepare, message):
    path = tmp_path / "x.db"
    prepare(path)
    before = path.read_bytes() if path.exists() else None
    with pytest.raises(DatabaseNotReadyError, match=message) as caught:
        with TestClient(create_app(settings_for(path))):
            pass
    assert "seed_database.py --runtime" in str(caught.value)
    assert (path.read_bytes() if path.exists() else None) == before


def test_wrong_revision_is_refused(db_path):
    query(db_path, "UPDATE alembic_version SET version_num = '9999'")
    with pytest.raises(DatabaseNotReadyError, match="revision"):
        with TestClient(create_app(settings_for(db_path))):
            pass


def test_health(client, db_path):
    assert client.get("/health").json() == {"status": "ok"}
    # Point the app at a missing file: Windows cannot delete a database that is open.
    missing = db_path.with_name("gone.db")
    client.app.state.settings = settings_for(missing)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"code": "DATABASE_UNAVAILABLE", "message": "The database is unavailable",
                               "details": {}}
    assert "gone.db" not in response.text and not missing.exists()


def test_health_does_not_take_the_write_lock(client, db_path):
    import sqlite3
    holder = sqlite3.connect(db_path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        assert client.get("/health").status_code == 200
    finally:
        holder.close()


def test_documentation_pages(client):
    for path, marker in (("/docs", "swagger-ui"), ("/redoc", "redoc"), ("/openapi.json", "create_transaction")):
        response = client.get(path)
        assert response.status_code == 200 and marker in response.text


def test_committed_schema_matches_application(client):
    committed = (PROJECT_ROOT / "openapi.json").read_text(encoding="utf-8")
    assert committed == render()
    assert client.get("/openapi.json").json() == json.loads(committed)


def test_contract():
    schema = create_app(Settings()).openapi()
    assert schema["servers"] == [{"url": "http://localhost:8000"}]
    assert (schema["info"]["title"], schema["info"]["version"]) == (
        "FinTrack \u2014 Personal Finance Tracker API", "1.0.0")
    operations = {(m.upper(), p): o for p, item in schema["paths"].items() for m, o in item.items()}
    expected = {("POST", "/transactions/"): ("create_transaction", "201"),
                ("GET", "/transactions/"): ("list_transactions", "200"),
                ("GET", "/transactions/summary"): ("get_summary", "200"),
                ("PATCH", "/transactions/{transaction_id}/reclassify"): ("reclassify_transaction", "200"),
                ("DELETE", "/transactions/{transaction_id}"): ("delete_transaction", "204"),
                ("GET", "/health"): ("health_check", "200")}
    assert set(operations) == set(expected)
    for key, (operation_id, success) in expected.items():
        operation = operations[key]
        assert operation["operationId"] == operation_id and success in operation["responses"]
        assert operation["tags"] == (["health"] if key[1] == "/health" else ["transactions"])
        for status, response in operation["responses"].items():
            if status >= "400":
                assert response["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorResponse")
    assert "content" not in operations["DELETE", "/transactions/{transaction_id}"]["responses"]["204"]

    models = schema["components"]["schemas"]
    assert "HTTPValidationError" not in models
    create = models["TransactionCreateRequest"]
    assert create["required"] == ["description", "amount", "transaction_type"]
    assert create["additionalProperties"] is False is models["ReclassifyRequest"]["additionalProperties"]
    assert create["properties"]["amount"]["type"] == "string"
    assert create["properties"]["amount"]["pattern"] == r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$"
    assert create["properties"]["transaction_type"]["enum"] == ["income", "expense"]
    for model, fields in (("TransactionResponse", ["amount"]), ("CategoryTotal", ["total"]),
                          ("MonthSummary", ["total_income", "total_expenses", "net_balance"])):
        for name in fields:
            prop = models[model]["properties"][name]
            assert prop["type"] == "string" and prop["pattern"]
    assert {"type": "string", "format": "date-time"} in models["TransactionResponse"]["properties"]["timestamp"]["anyOf"]
    listed = {p["name"]: p["required"] for p in operations["GET", "/transactions/"]["parameters"]}
    assert listed == {"month": False, "transaction_type": False, "category": False}


def test_overridden_port_is_listed_first_for_swagger():
    servers = create_app(Settings(), server_url="http://localhost:8001").openapi()["servers"]
    assert [s["url"] for s in servers] == ["http://localhost:8001", "http://localhost:8000"]


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
def test_preflight(client, origin, method):
    response = client.options("/transactions/1", headers={
        "Origin": origin, "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": "content-type"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert method in response.headers["access-control-allow-methods"]
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8000", "http://localhost:8000"])
def test_swagger_ui_works_from_either_loopback_name(client, origin):
    response = client.options("/transactions/", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert response.status_code == 200 and response.headers["access-control-allow-origin"] == origin


def test_other_origins_are_not_allowed(client):
    response = client.get("/transactions/", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers
    preflight = client.options("/transactions/", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 400


def test_cors_configuration(db_path):
    assert get_settings({"FINTRACK_CORS_ORIGINS": "http://localhost:3000/, https://a.test"}).cors_origins == (
        "http://localhost:3000", "https://a.test")
    for bad in ("*", "http://*.test", "localhost:5173"):
        with pytest.raises(ValueError):
            get_settings({"FINTRACK_CORS_ORIGINS": bad})


def test_main_refuses_unready_database(tmp_path):
    env = dict(os.environ, FINTRACK_DATABASE_PATH=str(tmp_path / "none.db"), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "main.py"), "--port", "1"],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 1 and "seed_database.py --runtime" in result.stderr
    assert "Traceback" not in result.stderr and list(tmp_path.glob("*.db")) == []
