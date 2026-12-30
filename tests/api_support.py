"""Helpers shared by the HTTP tests."""

import socket
import threading
import time
from contextlib import contextmanager
from dataclasses import replace

import uvicorn

from app.core.config import Settings

BOOKS = {"description": "Uber ride", "amount": "350.25", "transaction_type": "expense"}


def settings_for(path, **changes) -> Settings:
    return replace(Settings(database_path=path), **changes)


@contextmanager
def running_server(app):
    """A real uvicorn on a free loopback port, so requests arrive over real sockets."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            assert thread.is_alive() and time.monotonic() < deadline, "server did not start"
            time.sleep(0.01)
        yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
