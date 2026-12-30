"""Monetary rules. Business arithmetic is in integer paise; REAL exists only in storage.

SQLite REAL is binary floating point, not exact decimal storage. Every value in the
permitted range maps back to its paise by rounding amount * 100.

A JSON number is already a float when it arrives here, so digits beyond parser
precision are lost before validation. Strings are the canonical, exact input.
"""

import re
from decimal import ROUND_HALF_UP, Decimal

from app.core.categories import EXPENSE, INCOME
from app.core.errors import ValidationError

CANONICAL_AMOUNT = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]{1,2})?")  # use with fullmatch
MAX_AMOUNT = Decimal("999999999.99")


def _invalid(message: str) -> ValidationError:
    return ValidationError(message, code="INVALID_AMOUNT")


def parse_amount(value: object) -> int:
    """Validate a positive input amount and return integer paise. Never rounds."""
    if isinstance(value, bool):
        raise _invalid("amount must be a number or a decimal string")
    if isinstance(value, str):
        if not CANONICAL_AMOUNT.fullmatch(value):
            raise _invalid("amount must look like 12 or 12.50, without sign, spaces or exponent")
        number = Decimal(value)
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, float):
        number = Decimal(repr(value))
    else:
        raise _invalid("amount must be a number or a decimal string")
    if not number.is_finite():
        raise _invalid("amount must be finite")
    if number <= 0:
        raise _invalid("amount must be greater than zero")
    if number > MAX_AMOUNT:  # before quantize, which fails on huge values
        raise _invalid("amount must not exceed 999999999.99")
    if number != number.quantize(Decimal("0.01")):
        raise _invalid("amount must have at most two decimal places")
    return int(number * 100)


def apply_sign(paise: int, transaction_type: str) -> int:
    return {INCOME: paise, EXPENSE: -paise}[transaction_type]


def to_storage(signed_paise: int) -> float:
    return signed_paise / 100


def from_storage(amount: float) -> int:
    """Recover paise, rounding halves away from zero like SQLite's ROUND."""
    return int(Decimal(amount * 100).to_integral_value(ROUND_HALF_UP))


def format_paise(paise: int) -> str:
    units, cents = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}{units}.{cents:02d}"
