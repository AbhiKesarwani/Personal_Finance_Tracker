#!/usr/bin/env bash
# EXPERIMENTAL: reproduce every Phase 01 result. Logs go to spikes/evidence/.
set -euo pipefail
cd "$(dirname "$0")/.."
E=spikes/evidence
env/bin/python -u spikes/concurrency/experiment.py | tee $E/concurrency.log
env/bin/python -m pytest spikes --ignore=spikes/sdk/generated -v -s -p no:cacheprovider | tee $E/pytest.log
spikes/sdk/generate.sh 2>&1 | tee $E/generate.log
spikes/sdk/run_live.sh | tee $E/sdk-live.log
env/bin/python spikes/sdk/controls.py 2>/dev/null | tee $E/sdk-controls.log
sed -i "s#$(pwd)#<repo>#g; s#$HOME#~#g" $E/*.log   # no personal paths in committed evidence
