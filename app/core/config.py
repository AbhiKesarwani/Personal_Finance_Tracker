"""Typed application settings. Importing this module has no side effects."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "finance.db"
SAMPLE_DATABASE_PATH = PROJECT_ROOT / "data" / "sample_finance.db"

# Frozen by the architecture, deliberately not overridable.
REPORTING_TIMEZONE = timezone.utc
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@dataclass(frozen=True)
class Settings:
    database_path: Path = DEFAULT_DATABASE_PATH
    duplicate_window_seconds: int = 60
    busy_timeout_ms: int = 5000
    backend_port: int = 8000
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS


def resolve_database_path(value: str | os.PathLike) -> Path:
    """Relative paths are relative to the project root, never the working directory."""
    text = os.fspath(value).strip()
    if not text or text == ":memory:" or text.startswith("file:"):
        raise ValueError(f"database path must be a file path, got {value!r}")
    path = Path(text).expanduser()
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def _integer(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = env.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from None
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}, got {value}")
    return value


def _origins(env: Mapping[str, str]) -> tuple[str, ...]:
    raw = env.get("FINTRACK_CORS_ORIGINS")
    if raw is None:
        return DEFAULT_CORS_ORIGINS
    origins = tuple(item.strip().rstrip("/") for item in raw.split(",") if item.strip())
    if not all(o.startswith(("http://", "https://")) and "*" not in o for o in origins):
        raise ValueError("FINTRACK_CORS_ORIGINS must list explicit http(s) origins, without '*'")
    return origins


def get_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    path = env.get("FINTRACK_DATABASE_PATH")
    return Settings(
        database_path=DEFAULT_DATABASE_PATH if path is None else resolve_database_path(path),
        duplicate_window_seconds=_integer(env, "FINTRACK_DUPLICATE_WINDOW_SECONDS", 60, 1, 86_400),
        busy_timeout_ms=_integer(env, "FINTRACK_BUSY_TIMEOUT_MS", 5000, 0, 60_000),
        backend_port=_integer(env, "FINTRACK_PORT", 8000, 1, 65_535),
        cors_origins=_origins(env),
    )
