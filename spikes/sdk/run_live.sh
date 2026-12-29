#!/usr/bin/env bash
# Runs the live checks on a private loopback, so port 8000 is free even if the host uses it.
# Needs unprivileged user namespaces; no root. Where 8000 is free, run live_checks.py directly.
set -euo pipefail
cd "$(dirname "$0")/../.."
exec unshare -rn sh -c 'ip link set lo up && exec env/bin/python -u spikes/sdk/live_checks.py'
