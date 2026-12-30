"""Request and response models. Rules live in the domain modules; these only call them."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from app.core.categories import ALL_CATEGORIES, CATEGORIES
from app.core.errors import DomainError
from app.core.money import CANONICAL_AMOUNT, format_paise, parse_amount
from app.core.validation import validate_category, validate_description

TransactionType = Literal["income", "expense"]
_CATEGORY_HELP = "; ".join(f"{kind}: {', '.join(labels)}" for kind, labels in CATEGORIES.items())


def _domain(function):
    """Pydantic only treats ValueError as a validation failure."""
    def wrapper(value):
        try:
            return function(value)
        except DomainError as exc:
            raise ValueError(exc.message) from None
    return wrapper


def _number_to_string(value: Any) -> Any:
    """Compatibility: JSON numbers become canonical strings; the schema stays 'string'."""
    if isinstance(value, (int, float)):  # includes bool, which parse_amount rejects
        return format_paise(parse_amount(value))
    return value


def _checked_amount(value: str) -> str:
    parse_amount(value)
    return value


# ORDER MATTERS: Field(pattern=...) must precede BeforeValidator or it leaves the schema.
AmountInput = Annotated[
    str,
    Field(pattern=f"^{CANONICAL_AMOUNT.pattern}$", examples=["350.25"],
          description="Positive, at most 999999999.99, two decimals. A decimal string is canonical; "
                      "JSON numbers are accepted but limited to JSON parser precision."),
    BeforeValidator(_domain(_number_to_string)),
    AfterValidator(_domain(_checked_amount)),
]


class TransactionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: Annotated[str, AfterValidator(_domain(validate_description))] = Field(
        examples=["Uber ride"], json_schema_extra={"minLength": 1},
        description="Trimmed; 1 to 255 characters after trimming.")
    amount: AmountInput
    transaction_type: TransactionType


class ReclassifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Annotated[str, AfterValidator(_domain(validate_category))] = Field(
        examples=["Travel"], description=f"One of: {', '.join(ALL_CATEGORIES)}. Must fit the "
                                         f"transaction's type ({_CATEGORY_HELP}).")


class TransactionResponse(BaseModel):
    id: int
    description: str
    amount: str = Field(pattern=r"^[0-9]+\.[0-9]{2}$", examples=["350.25"],
                        description="Positive magnitude; direction is transaction_type.")
    transaction_type: TransactionType
    category: str
    auto_tagged: bool
    timestamp: datetime | None = Field(description="UTC. Null only for rows written outside the API.")
