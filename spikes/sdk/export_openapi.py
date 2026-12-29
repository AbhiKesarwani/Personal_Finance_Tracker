import json, sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here.parent), str(here.parent / "money"), str(here)]
from app import app

(here / "openapi.json").write_text(json.dumps(app.openapi(), indent=2) + "\n")
