#!/usr/bin/env bash
# Backend (with the SDK) and frontend tests. Run ./setupdev.sh first.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
env/bin/python -m pip install -r requirements-dev.txt
env/bin/python -m pytest
cd frontend
npm test
