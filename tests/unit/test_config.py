"""Group A: configuration."""

import os
import subprocess
import sys
from datetime import timezone
from pathlib import Path

import pytest

from app.core.config import (DEFAULT_DATABASE_PATH, PROJECT_ROOT, REPORTING_TIMEZONE,
                             get_settings, resolve_database_path)


def test_defaults():
    settings = get_settings({})
    assert settings.database_path == PROJECT_ROOT / "data" / "finance.db" == DEFAULT_DATABASE_PATH
    assert (settings.duplicate_window_seconds, settings.busy_timeout_ms, settings.backend_port) == (60, 5000, 8000)
    assert REPORTING_TIMEZONE is timezone.utc


def test_environment_overrides(tmp_path):
    settings = get_settings({"FINTRACK_DATABASE_PATH": str(tmp_path / "x.db"),
                             "FINTRACK_DUPLICATE_WINDOW_SECONDS": "30",
                             "FINTRACK_BUSY_TIMEOUT_MS": "250", "FINTRACK_PORT": "8100"})
    assert settings.database_path == tmp_path / "x.db"
    assert (settings.duplicate_window_seconds, settings.busy_timeout_ms, settings.backend_port) == (30, 250, 8100)


@pytest.mark.parametrize("env", [
    {"FINTRACK_PORT": "abc"}, {"FINTRACK_PORT": "0"}, {"FINTRACK_DUPLICATE_WINDOW_SECONDS": "0"},
    {"FINTRACK_BUSY_TIMEOUT_MS": "-1"}, {"FINTRACK_DATABASE_PATH": ""},
    {"FINTRACK_DATABASE_PATH": ":memory:"}, {"FINTRACK_DATABASE_PATH": "file:x?mode=ro"},
])
def test_invalid_values_fail_loudly(env):
    with pytest.raises(ValueError):
        get_settings(env)


def test_relative_paths_ignore_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert resolve_database_path("data/other.db") == PROJECT_ROOT / "data" / "other.db"


def test_import_creates_nothing(tmp_path):
    target = tmp_path / "sub" / "never.db"
    env = dict(os.environ, FINTRACK_DATABASE_PATH=str(target), PYTHONPATH=str(PROJECT_ROOT),
               PYTHONDONTWRITEBYTECODE="1")
    code = ("import app.core.config, app.db.session, app.db.models;"
            "assert app.db.session.get_engine.cache_info().currsize == 0")
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, check=True)
    assert list(tmp_path.glob("**/*.db*")) == []
    assert not target.parent.exists()


def test_each_test_is_isolated_from_runtime_database(tmp_path):
    assert get_settings().database_path == tmp_path / "default.db"
