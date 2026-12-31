#!/usr/bin/env python
"""Install FinTrack into the current virtual environment.

Run through setupdev.bat or setupdev.sh, which create env/ first. Safe to repeat:
an existing database is migrated but never reseeded or overwritten.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SetupError(Exception):
    pass


def step(title: str, command: list[str], cwd: Path = ROOT) -> None:
    print(f"\n==> {title}", flush=True)
    if subprocess.run(command, cwd=cwd).returncode:
        raise SetupError(f"{title} failed. Fix the error shown above and run setup again.")


def node_tools() -> str:
    """Return the npm executable after checking that Node.js is new enough."""
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise SetupError("Node.js with npm is required (22.12 or newer, or 24): https://nodejs.org")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    try:
        major, minor = (int(part) for part in version.lstrip("v").split(".")[:2])
    except ValueError:
        raise SetupError(f"could not read the Node.js version from {version!r}") from None
    if not (major >= 24 or (major == 22 and minor >= 12)):
        raise SetupError(f"Node.js {version} is too old or unsupported; install 22.12+ or 24.")
    print(f"Python {sys.version.split()[0]}, Node.js {version}")
    return npm


def main() -> int:
    try:
        if sys.version_info[:2] not in ((3, 11), (3, 12)):
            raise SetupError(f"env/ uses Python {sys.version.split()[0]}; 3.11 or 3.12 is required. "
                             "Rename or delete env/ and run setup again.")
        if sys.prefix == sys.base_prefix:
            raise SetupError("run setupdev.bat or setupdev.sh; this script installs only into env/")
        npm = node_tools()
        pip = [sys.executable, "-m", "pip"]
        if subprocess.run([*pip, "--version"], capture_output=True).returncode:
            step("Adding pip to the environment", [sys.executable, "-m", "ensurepip", "--upgrade"])
        step("Installing backend requirements", [*pip, "install", "-r", "requirements.txt"])
        step("Installing the generated Python SDK", [*pip, "install", "./finance_sdk"])
        step("Installing frontend dependencies (npm ci)", [npm, "ci"], ROOT / "frontend")
        # The seed script also migrates. It must run before any plain "alembic upgrade",
        # which would create the file and make a new install look like an existing one.
        step("Preparing the database", [sys.executable, "scripts/seed_database.py", "--runtime"])
    except (SetupError, OSError) as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1
    print("\nSetup complete. Start the application with runapplication.bat (Windows) "
          "or ./runapplication.sh (Linux).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
