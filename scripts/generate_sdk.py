#!/usr/bin/env python
"""Regenerate finance_sdk/ from openapi.json with the official OpenAPI Generator CLI.

  python -m pip install -r requirements-sdk.txt
  python scripts/generate_sdk.py            regenerate
  python scripts/generate_sdk.py --check    fail if finance_sdk/ differs; changes nothing
"""

import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "finance_sdk"
GENERATOR_VERSION = "7.29.0"
LOCAL_ARTIFACTS = {"__pycache__", "build", "dist", "finance_sdk.egg-info"}  # made by pip install


def generator() -> str:
    found = shutil.which("openapi-generator-cli", path=sysconfig.get_path("scripts"))
    if not found:
        raise SystemExit("ERROR: generator missing. Run: python -m pip install -r requirements-sdk.txt")
    version = subprocess.run([found, "version"], capture_output=True, text=True, check=True).stdout.strip()
    if version != GENERATOR_VERSION:
        raise SystemExit(f"ERROR: generator {GENERATOR_VERSION} required, found {version}")
    return found


def generate(output: Path) -> None:
    output.mkdir()
    shutil.copy(ROOT / "openapi-generator-ignore", output / ".openapi-generator-ignore")
    command = [generator(), "generate", "-i", "openapi.json", "-g", "python", "-o", str(output),
               "-c", "openapi-generator-config.yaml"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode or not (output / "finance_sdk" / "__init__.py").is_file():
        raise SystemExit(f"ERROR: generation failed\n{result.stdout[-3000:]}{result.stderr[-3000:]}")


def files(root: Path) -> dict[str, bytes]:
    """Relative path -> content with newlines normalized."""
    found = {}
    for directory, names, filenames in os.walk(root):
        names[:] = [n for n in names if n not in LOCAL_ARTIFACTS]
        for name in filenames:
            path = Path(directory, name)
            found[path.relative_to(root).as_posix()] = path.read_bytes().replace(b"\r\n", b"\n")
    return found


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "sdk"
        generate(fresh)
        if "--check" in sys.argv[1:]:
            new, committed = files(fresh), files(TARGET)
            changed = sorted(n for n in new.keys() | committed.keys() if new.get(n) != committed.get(n))
            if changed:
                print("finance_sdk/ differs from a fresh generation: " + ", ".join(changed), file=sys.stderr)
                return 1
            print(f"finance_sdk/ matches a fresh generation ({len(new)} files)")
            return 0
        # Replace only an empty directory or earlier generator output, so no hand-made file is lost.
        if TARGET.exists():
            if any(TARGET.iterdir()) and not (TARGET / ".openapi-generator" / "FILES").is_file():
                raise SystemExit(f"ERROR: {TARGET} is not generator output; not touching it")
            shutil.rmtree(TARGET)
        shutil.copytree(fresh, TARGET)
        print(f"Generated {TARGET} ({len(files(TARGET))} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
