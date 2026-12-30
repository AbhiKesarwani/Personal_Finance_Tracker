"""Public-facing results: plain values, independent of the database session."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TransactionResult:
    id: int
    description: str
    amount: str  # positive magnitude; direction is transaction_type
    transaction_type: str
    category: str
    auto_tagged: bool
    timestamp: datetime | None


@dataclass(frozen=True)
class CategoryTotal:
    category: str
    transaction_type: str
    total: str
    count: int


@dataclass(frozen=True)
class MonthSummary:
    month: str
    total_income: str
    total_expenses: str
    net_balance: str  # signed
    categories: tuple[CategoryTotal, ...]


@dataclass(frozen=True)
class Summary:
    months: tuple[MonthSummary, ...]
