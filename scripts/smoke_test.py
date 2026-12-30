#!/usr/bin/env python
"""Start `python main.py` on a temporary database and walk through the API over HTTP.

  python scripts/smoke_test.py [--port 8001]

Stops only the server it started. The configured runtime database is not touched.
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8001)
    port = parser.parse_args().port
    with socket.socket() as probe:
        if os.name != "nt":  # on Windows this option would allow binding a busy port
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            print(f"ERROR: port {port} is in use; choose another with --port", file=sys.stderr)
            return 1

    with tempfile.TemporaryDirectory() as tmp:
        database = Path(tmp) / "smoke.db"
        config = Config(str(ROOT / "alembic.ini"))
        config.attributes["database_path"] = database
        command.upgrade(config, "head")
        server = subprocess.Popen(
            [sys.executable, str(ROOT / "main.py"), "--port", str(port)],
            env=dict(os.environ, FINTRACK_DATABASE_PATH=str(database)),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as http:
                walk(http, server)
        finally:
            server.terminate()
            server.wait(timeout=10)
            print(f"server process {server.pid} stopped")
    print("SMOKE TEST PASSED")
    return 0


def walk(http: httpx.Client, server: subprocess.Popen) -> None:
    for _ in range(100):
        if server.poll() is not None:
            raise SystemExit("server exited during startup")
        try:
            http.get("/health")
            break
        except httpx.TransportError:
            time.sleep(0.1)

    def call(expected: int, method: str, path: str, body: dict | None = None):
        response = http.request(method, path, json=body)
        data = response.json() if response.content else None
        print(f"{method} {path} {json.dumps(body) if body else ''}\n  {response.status_code} "
              f"{json.dumps(data) if data is not None else '(empty body)'}")
        if response.status_code != expected:
            raise SystemExit(f"expected {expected}, got {response.status_code}")
        return data

    expense = {"description": "Uber ride", "amount": "350.25", "transaction_type": "expense"}
    call(200, "GET", "/health")
    first = call(201, "POST", "/transactions/", expense)
    call(409, "POST", "/transactions/", expense)
    call(201, "POST", "/transactions/",
         {"description": "Monthly salary", "amount": "50000", "transaction_type": "income"})
    assert len(call(200, "GET", "/transactions/")) == 2
    assert call(200, "GET", "/transactions/summary")["months"][0]["net_balance"] == "49649.75"
    changed = call(200, "PATCH", f"/transactions/{first['id']}/reclassify", {"category": "Travel"})
    assert changed["auto_tagged"] is False
    categories = call(200, "GET", "/transactions/summary")["months"][0]["categories"]
    assert [c["category"] for c in categories] == ["Travel", "Salary"]
    call(204, "DELETE", f"/transactions/{first['id']}")
    assert [t["category"] for t in call(200, "GET", "/transactions/")] == ["Salary"]
    assert call(200, "GET", "/transactions/summary")["months"][0]["total_expenses"] == "0.00"

    schema = http.get("/openapi.json").json()
    print(f"GET /openapi.json\n  200 servers={[s['url'] for s in schema['servers']]} "
          f"paths={sorted(schema['paths'])}")
    print(f"GET /docs\n  {http.get('/docs').status_code}")


if __name__ == "__main__":
    raise SystemExit(main())
