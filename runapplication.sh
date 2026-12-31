#!/usr/bin/env bash
# Starts the FinTrack backend and frontend together. Ctrl+C stops both.
# Options: --backend-port N  --frontend-port N  --check
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
if [ ! -x env/bin/python ]; then
  echo "ERROR: the application is not set up. Run ./setupdev.sh first." >&2
  exit 1
fi
exec env/bin/python -u scripts/launch.py "$@"
