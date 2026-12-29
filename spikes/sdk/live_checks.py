"""EXPERIMENTAL SP-06: real server on localhost:8000, generated client + raw HTTP.

Must run where port 8000 is free (see run_live.sh).
"""

import collections
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[1]

import httpx

import finance_sdk
from finance_sdk import ApiClient
from finance_sdk.api.transactions_api import TransactionsApi
from finance_sdk.exceptions import ApiException
from finance_sdk.models.reclassify_request import ReclassifyRequest
from finance_sdk.models.transaction_create_request import TransactionCreateRequest

BASE = "http://localhost:8000"
failures = []


def check(label, condition, detail=""):
    print(f"[{'PASS' if condition else 'FAIL'}] {label}" + (f"  -> {detail}" if detail else ""))
    if not condition:
        failures.append(label)


def expect_api_error(call):
    try:
        call()
    except ApiException as exc:
        return exc
    return None


def expect_value_error(call) -> bool:
    try:
        call()
    except ValueError:
        return True
    return False


def main() -> int:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", 8000))  # raises if the port is taken
    print("port 8000 is free; package:", finance_sdk.__file__)
    tmp = tempfile.TemporaryDirectory()
    db = str(Path(tmp.name) / "live.db")
    log = open(Path(tmp.name) / "server.log", "w+")
    env = dict(os.environ, SPIKE_DB=db, SPIKE_BUSY_MS="500",
               PYTHONPATH=f"{repo / 'spikes'}:{repo / 'spikes' / 'money'}")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--app-dir", str(here),
         "--host", "127.0.0.1", "--port", "8000"], env=env, stdout=log, stderr=log)
    try:
        for _ in range(100):
            try:
                httpx.get(f"{BASE}/openapi.json", timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(0.1)
        run_checks(db)
    finally:
        server.terminate()
        server.wait(timeout=10)
        log.seek(0)
        text = log.read()
        check("no traceback in server log", "Traceback" not in text, text[-600:] if "Traceback" in text else "")
        check("experimental server stopped", server.poll() is not None, f"pid {server.pid}")
        tmp.cleanup()
    print("FAILURES:", failures or "none")
    return 1 if failures else 0


def run_checks(db):
    client = ApiClient()
    api = TransactionsApi(client)
    check("default ApiClient host is http://localhost:8000", client.configuration.host == BASE,
          client.configuration.host)

    schemas = httpx.get(f"{BASE}/openapi.json").json()["components"]["schemas"]
    amount = schemas["TransactionCreateRequest"]["properties"]["amount"]
    check("request amount is plain string with pattern", amount["type"] == "string" and "pattern" in amount
          and "anyOf" not in amount, amount.get("pattern"))
    check("response amounts carry patterns", all("pattern" in schemas[m]["properties"][f] for m, f in [
        ("TransactionRecord", "amount"), ("CategoryTotal", "total"), ("MonthSummary", "net_balance")]))
    rejected = expect_value_error(lambda: TransactionCreateRequest(
        description="x", amount="1e2", transaction_type="expense"))
    check("generated model rejects '1e2' client-side", rejected)

    created = api.create_transaction_with_http_info(TransactionCreateRequest(
        description="Lunch", amount="12.50", transaction_type="expense"))
    txn = created.data
    check("SDK create returns 201", created.status_code == 201, created.raw_data.decode())
    check("amount round-trips as str '12.50'", txn.amount == "12.50" and type(txn.amount) is str)
    check("timestamp is aware UTC", txn.timestamp.utcoffset() is not None and txn.timestamp.utcoffset().total_seconds() == 0,
          txn.timestamp.isoformat())

    exc = expect_api_error(lambda: api.create_transaction(TransactionCreateRequest(
        description="  LUNCH ", amount="12.5", transaction_type="expense")))
    check("SDK duplicate -> 409 with typed ErrorResponse",
          exc is not None and exc.status == 409 and exc.data.code == "DUPLICATE_TRANSACTION",
          exc.body if exc else "no error")

    r = httpx.post(f"{BASE}/transactions/", json={"description": "Bus", "amount": 40, "transaction_type": "expense"})
    check("raw numeric JSON int accepted", r.status_code == 201 and r.json()["amount"] == "40.00", r.text)
    r = httpx.post(f"{BASE}/transactions/", json={"description": "Tea", "amount": 12.5, "transaction_type": "expense"})
    check("raw numeric JSON float accepted", r.status_code == 201 and r.json()["amount"] == "12.50", r.text)
    check("raw timestamp ends with Z", r.json()["timestamp"].endswith("Z"), r.json()["timestamp"])

    listed = api.list_transactions()
    check("SDK list", [t.description for t in listed] == ["Lunch", "Bus", "Tea"], str([t.amount for t in listed]))
    check("SDK list with filters", len(api.list_transactions(transaction_type="expense", category="Other")) == 3)
    summary = api.get_summary(month="2026-12")
    check("SDK nested summary models", summary.months[0].categories[0].total == "12.50"
          and summary.months[0].net_balance == "-12.50")
    changed = api.reclassify_transaction(txn.id, ReclassifyRequest(category="Travel"))
    check("SDK reclassify sets auto_tagged=false", changed.category == "Travel" and changed.auto_tagged is False)

    deleted = api.delete_transaction_with_http_info(txn.id)
    check("SDK delete -> 204, data None, empty body",
          deleted.status_code == 204 and deleted.data is None and deleted.raw_data == b"")
    exc = expect_api_error(lambda: api.delete_transaction(txn.id))
    check("SDK delete missing -> 404", exc is not None and exc.status == 404 and exc.data.code == "TRANSACTION_NOT_FOUND")

    r = httpx.delete(f"{BASE}/transactions/99999999999999999999")
    check("id beyond int64 -> 422, not 500", r.status_code == 422, r.text[:120])
    exc = expect_api_error(lambda: api.list_transactions_with_http_info(month="2026-12\n"))
    check("month with trailing newline rejected", exc is not None, type(exc).__name__)

    bad = {
        "NaN": b'{"description":"x","amount":NaN,"transaction_type":"expense"}',
        "Infinity": b'{"description":"x","amount":Infinity,"transaction_type":"expense"}',
        "-Infinity": b'{"description":"x","amount":-Infinity,"transaction_type":"expense"}',
        "1e400": b'{"description":"x","amount":1e400,"transaction_type":"expense"}',
        "string NaN": b'{"description":"x","amount":"NaN","transaction_type":"expense"}',
        "zero": b'{"description":"x","amount":0,"transaction_type":"expense"}',
        "negative": b'{"description":"x","amount":"-5","transaction_type":"expense"}',
        "three decimals": b'{"description":"x","amount":12.345,"transaction_type":"expense"}',
        "exponent string": b'{"description":"x","amount":"1e2","transaction_type":"expense"}',
        "padded": b'{"description":"x","amount":" 7 ","transaction_type":"expense"}',
        "trailing newline": b'{"description":"x","amount":"7\\n","transaction_type":"expense"}',
        "boolean": b'{"description":"x","amount":true,"transaction_type":"expense"}',
        "over max": b'{"description":"x","amount":"1000000000","transaction_type":"expense"}',
        "huge float": b'{"description":"x","amount":1e300,"transaction_type":"expense"}',
        "400-digit int": b'{"description":"x","amount":1' + b"0" * 400 + b',"transaction_type":"expense"}',
        "5000-digit int": b'{"description":"x","amount":1' + b"0" * 5000 + b',"transaction_type":"expense"}',
        "lone surrogate": b'{"description":"\\ud800","amount":"1","transaction_type":"expense"}',
        "blank description": b'{"description":"   ","amount":"1","transaction_type":"expense"}',
        "bad type": b'{"description":"x","amount":"1","transaction_type":"transfer"}',
        "broken JSON": b'{"description":',
        "not UTF-8": b'\xff\xfe\x00',
        "deep nesting": b"[" * 100000,
        "body is NaN": b"NaN",
    }
    outcomes = {}
    for name, body in bad.items():
        r = httpx.post(f"{BASE}/transactions/", content=body, headers={"content-type": "application/json"})
        ok = r.status_code == 422 and set(r.json()) == {"code", "message", "details"}
        outcomes[name] = r.status_code if ok else (r.status_code, r.text[:200])
    check(f"{len(bad)} malformed bodies -> 422 standard shape",
          all(v == 422 for v in outcomes.values()),
          str({k: v for k, v in outcomes.items() if v != 422} or "all 422"))

    exc = expect_api_error(lambda: api.create_transaction(TransactionCreateRequest.model_construct(
        description="x", amount="0", transaction_type="expense")))
    check("SDK server-side 422 is typed", exc is not None and exc.status == 422 and exc.data.code == "VALIDATION_ERROR")

    holder = sqlite3.connect(db, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    began = time.monotonic()
    exc = expect_api_error(lambda: api.create_transaction(TransactionCreateRequest(
        description="locked", amount="1", transaction_type="expense")))
    elapsed = time.monotonic() - began
    check("lock held -> 503 + Retry-After over HTTP",
          exc is not None and exc.status == 503 and exc.headers.get("retry-after") == "1",
          f"{elapsed:.2f}s {exc.body if exc else ''}")
    check("reads served while write lock is held", len(api.list_transactions()) == 2)
    holder.execute("ROLLBACK")
    holder.close()
    check("write succeeds after release", api.create_transaction(TransactionCreateRequest(
        description="locked", amount="1", transaction_type="expense")).amount == "1.00")

    start, codes = threading.Barrier(20, timeout=20), []
    for run in range(5):
        codes.clear()

        def post():
            with httpx.Client(timeout=30) as h:
                start.wait()
                codes.append(h.post(f"{BASE}/transactions/", json={
                    "description": f"burst {run}", "amount": "99.00", "transaction_type": "expense"}).status_code)

        threads = [threading.Thread(target=post) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        rows = sum(t.description == f"burst {run}" for t in api.list_transactions())
        check(f"HTTP burst {run + 1}: 20 POSTs", collections.Counter(codes) == {201: 1, 409: 19} and rows == 1,
              f"{dict(collections.Counter(codes))} rows={rows}")

    docs = httpx.get(f"{BASE}/docs")
    check("Swagger UI page served", docs.status_code == 200 and "swagger-ui" in docs.text)
    live = httpx.get(f"{BASE}/openapi.json").json()
    import json
    check("live schema equals exported schema", live == json.loads((here / "openapi.json").read_text()))


if __name__ == "__main__":
    raise SystemExit(main())
