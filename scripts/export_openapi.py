#!/usr/bin/env python
"""Write openapi.json from the application (default settings, no server, no database).

  python scripts/export_openapi.py [--check]
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import Settings
from app.main import create_app

TARGET = ROOT / "openapi.json"


def render() -> str:
    return json.dumps(create_app(Settings()).openapi(), indent=2) + "\n"


def main() -> int:
    if "--check" in sys.argv[1:]:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != render():
            print("openapi.json is out of date; run python scripts/export_openapi.py", file=sys.stderr)
            return 1
        return 0
    TARGET.write_text(render(), encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
