"""Injectable UTC clock. Services take a `Clock` so tests can fix the time."""

from collections.abc import Callable
from datetime import datetime, timezone

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    """Current time as an aware UTC datetime at whole-second precision."""
    return datetime.now(timezone.utc).replace(microsecond=0)
