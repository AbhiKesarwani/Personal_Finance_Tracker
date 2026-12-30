"""Input validation shared by the services."""

import re
from datetime import datetime, timezone

from app.core.categories import ALL_CATEGORIES, CATEGORIES, TRANSACTION_TYPES
from app.core.errors import ValidationError

MAX_DESCRIPTION_LENGTH = 255
MAX_ID = 2**63 - 1
_MONTH = re.compile(r"([0-9]{4})-(0[1-9]|1[0-2])")


def validate_description(value: object) -> str:
    """Return the trimmed description, otherwise unchanged."""
    def fail(message):
        return ValidationError(message, code="INVALID_DESCRIPTION")

    if not isinstance(value, str):
        raise fail("description must be a string")
    text = value.strip()
    if not text:
        raise fail("description must not be blank")
    if len(text) > MAX_DESCRIPTION_LENGTH:
        raise fail(f"description must be at most {MAX_DESCRIPTION_LENGTH} characters")
    if any("\ud800" <= char <= "\udfff" for char in text):  # cannot be stored as UTF-8
        raise fail("description contains invalid characters")
    return text


def validate_transaction_type(value: object) -> str:
    if not isinstance(value, str) or value not in TRANSACTION_TYPES:
        raise ValidationError("transaction_type must be 'income' or 'expense'",
                              code="INVALID_TRANSACTION_TYPE")
    return value


def validate_category(value: object, transaction_type: str | None = None) -> str:
    """Exact label match; with a transaction_type the category must fit that direction."""
    allowed = ALL_CATEGORIES if transaction_type is None else CATEGORIES[transaction_type]
    if not isinstance(value, str) or value not in allowed:
        raise ValidationError(
            "unknown category" if transaction_type is None
            else f"category is not valid for {transaction_type}",
            code="INVALID_CATEGORY", details={"allowed": list(allowed)})
    return value


def month_bounds(value: object) -> tuple[datetime, datetime | None]:
    """UTC half-open interval for 'YYYY-MM'. The end of 9999-12 is open (None)."""
    match = _MONTH.fullmatch(value) if isinstance(value, str) else None
    if not match or match[1] == "0000":
        raise ValidationError("month must be a real month in YYYY-MM form", code="INVALID_MONTH")
    year, month = int(match[1]), int(match[2])
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if (year, month) == (9999, 12):
        return start, None
    return start, datetime(year + month // 12, month % 12 + 1, 1, tzinfo=timezone.utc)


def validate_id(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_ID:
        raise ValidationError("transaction_id must be a positive integer")
    return value
