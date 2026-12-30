#!/usr/bin/env python
"""Start the FinTrack API on localhost:  python main.py [--port N]"""

import argparse
import sys

import uvicorn

from app.core.config import get_settings
from app.db.readiness import DatabaseNotReadyError, check_database
from app.main import create_app

HOST = "127.0.0.1"  # no authentication, so never exposed to the network


def main(argv: list[str] | None = None) -> int:
    try:
        settings = get_settings()
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=settings.backend_port,
                        help="default: FINTRACK_PORT or 8000")
    port = parser.parse_args(argv).port
    if not 1 <= port <= 65535:
        parser.error("--port must be between 1 and 65535")
    try:
        check_database(settings.database_path)
    except DatabaseNotReadyError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    uvicorn.run(create_app(settings, server_url=f"http://localhost:{port}"), host=HOST, port=port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
