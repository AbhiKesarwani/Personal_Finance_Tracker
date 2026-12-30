#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec env/bin/python scripts/generate_sdk.py "$@"
