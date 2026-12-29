"""EXPERIMENTAL negative controls: what goes wrong WITHOUT each safeguard."""

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Union

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

repo = Path(__file__).resolve().parents[2]


class Naive(BaseModel):
    amount: Union[str, float]


class Strict(BaseModel):
    amount: str


naive = FastAPI()


@naive.post("/x")
def union_amount(body: Naive):
    return {}


@naive.post("/y")
def plain(body: Strict):
    return {}


r = TestClient(naive, raise_server_exceptions=False).post(
    "/y", content=b'{"amount": NaN}', headers={"content-type": "application/json"})
print("C1 default FastAPI, NaN body ->", r.status_code)

with tempfile.TemporaryDirectory() as tmp:
    spec = Path(tmp) / "openapi.json"
    spec.write_text(json.dumps(naive.openapi()))
    subprocess.run([repo / "env/bin/openapi-generator-cli", "generate", "-i", spec, "-g", "python",
                    "-o", Path(tmp) / "out", "--additional-properties", "packageName=control_sdk"],
                   check=True, capture_output=True)
    models = sorted(p.name for p in (Path(tmp) / "out/control_sdk/models").glob("*.py"))
    print("C2 union amount, generated models ->", models)
    config = (Path(tmp) / "out/control_sdk/configuration.py").read_text()
    print("C3 no `servers`, default host ->",
          next(line.strip() for line in config.splitlines() if 'self._base_path = "' in line or '_base_path = "' in line))
