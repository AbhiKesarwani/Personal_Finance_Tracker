"""Twenty identical POSTs over real sockets against the production application."""

import collections
import threading

import httpx
import pytest

from app.main import create_app
from tests.api_support import BOOKS, running_server, settings_for
from tests.conftest import query


@pytest.mark.parametrize("run", range(1, 6))
def test_concurrent_http_creation(db_path, run):
    app = create_app(settings_for(db_path))
    barrier, outcomes = threading.Barrier(20, timeout=30), []
    with running_server(app) as url:

        def post():
            try:
                with httpx.Client(base_url=url, timeout=30) as http:
                    barrier.wait()
                    outcomes.append(http.post("/transactions/", json=BOOKS).status_code)
            except Exception as exc:
                outcomes.append(f"{type(exc).__name__}")

        threads = [threading.Thread(target=post) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        rows = query(db_path, "SELECT COUNT(*) FROM transactions")[0][0]
        print(f"\nrun {run}: requests={len(outcomes)} {dict(collections.Counter(outcomes))} rows={rows}")
        assert collections.Counter(outcomes) == {201: 1, 409: 19} and rows == 1
