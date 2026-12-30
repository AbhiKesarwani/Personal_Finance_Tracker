from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.transactions import TransactionType

Money = Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]{2}$")]
SignedMoney = Annotated[str, Field(pattern=r"^-?[0-9]+\.[0-9]{2}$")]


class CategoryTotal(BaseModel):
    category: str
    transaction_type: TransactionType
    total: Money
    count: int


class MonthSummary(BaseModel):
    month: str
    total_income: Money
    total_expenses: Money
    net_balance: SignedMoney
    categories: list[CategoryTotal]


class MonthlySummaryResponse(BaseModel):
    months: list[MonthSummary]
