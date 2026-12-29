#!/usr/bin/env bash
# EXPERIMENTAL: export schema, validate, generate, install. Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=env/bin/python
GEN=env/bin/openapi-generator-cli
$PY spikes/sdk/export_openapi.py
$GEN version
$GEN validate -i spikes/sdk/openapi.json
rm -rf spikes/sdk/generated
$GEN generate -i spikes/sdk/openapi.json -g python -o spikes/sdk/generated \
     -c spikes/sdk/generator-config.yaml > spikes/sdk/generate.log 2>&1
uv pip install --python $PY --reinstall-package finance-sdk ./spikes/sdk/generated
