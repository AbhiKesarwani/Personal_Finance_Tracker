#!/usr/bin/env bash
# EXPERIMENTAL: reproduce the design experiments. Logs go to spikes/evidence/.
set -euo pipefail
cd "$(dirname "$0")/.."
E=spikes/evidence
env/bin/python -u spikes/concurrency/experiment.py | tee $E/concurrency.log
env/bin/python -m pytest spikes -v -s -p no:cacheprovider | tee $E/pytest.log
sed -i "s#$(pwd)#<repo>#g; s#$HOME#~#g" $E/*.log   # no personal paths in committed evidence
