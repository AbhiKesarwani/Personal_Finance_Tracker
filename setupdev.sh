#!/usr/bin/env bash
# FinTrack setup for Linux. Safe to run again. No sudo needed.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

supported() { "$1" -c 'import sys; sys.exit(sys.version_info[:2] not in [(3, 11), (3, 12)])' >/dev/null 2>&1; }

if [ ! -x env/bin/python ]; then
  if [ -e env ]; then
    echo "ERROR: env/ exists but has no env/bin/python. Rename or delete it, then run setup again." >&2
    exit 1
  fi
  python=""
  for candidate in python3.12 python3.11 python3; do
    if supported "$candidate"; then python=$candidate; break; fi
  done
  if [ -z "$python" ]; then
    echo "ERROR: Python 3.11 or 3.12 is required." >&2
    exit 1
  fi
  echo "Creating the Python environment in env/ ..."
  if ! "$python" -m venv env >/dev/null 2>&1; then
    rm -rf env  # partial environment created just above
    if command -v uv >/dev/null 2>&1; then
      uv venv --seed --python "$(command -v "$python")" env
    else
      echo "ERROR: $python cannot create virtual environments. Install your distribution's" >&2
      echo "venv package (Debian/Ubuntu: python3-venv) or uv, then run setup again." >&2
      exit 1
    fi
  fi
fi

exec env/bin/python -u scripts/setup_app.py
