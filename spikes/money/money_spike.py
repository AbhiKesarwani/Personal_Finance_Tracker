"""EXPERIMENTAL SP-03: pure monetary rules. Not the production money.py."""

import re
from decimal import Decimal

AMOUNT_PATTERN = r"^(0|[1-9][0-9]{0,8})(\.[0-9]{1,2})?$"
MAX_AMOUNT = Decimal("999999999.99")
CENT = Decimal("0.01")


def parse_amount(value) -> int:
    """Return positive integer paise or raise ValueError. Never rounds."""
    if isinstance(value, bool):
        raise ValueError("boolean is not an amount")
    if isinstance(value, str):
        if not re.fullmatch(AMOUNT_PATTERN, value):  # fullmatch: '$' alone allows '\n'
            raise ValueError("not a canonical decimal string")
        number = Decimal(value)
    elif isinstance(value, (int, float)):
        number = Decimal(repr(value))
    else:
        raise ValueError("unsupported type")
    if not number.is_finite():
        raise ValueError("amount must be finite")
    if not 0 < number <= MAX_AMOUNT:  # range first, so quantize cannot overflow
        raise ValueError("amount out of range")
    if number != number.quantize(CENT):
        raise ValueError("more than two decimal places")
    return int(number * 100)


def signed_paise(paise: int, transaction_type: str) -> int:
    return {"income": paise, "expense": -paise}[transaction_type]


def to_real(paise: int) -> float:
    return paise / 100


def from_real(amount: float) -> int:
    return round(amount * 100)


def format_paise(paise: int) -> str:
    units, cents = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}{units}.{cents:02d}"
