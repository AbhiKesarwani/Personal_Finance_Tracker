"""Monthly summaries in exact integer paise.

Months are UTC, newest first. Categories are ordered by transaction_type, then name.
"""

from sqlalchemy.orm import Session

from app.core.categories import EXPENSE, INCOME
from app.core.money import format_paise
from app.core.validation import month_bounds
from app.repositories.transactions import TransactionRepository
from app.services.results import CategoryTotal, MonthSummary, Summary
from app.services.transactions import transaction


def get_summary(session: Session, month: object = None) -> Summary:
    start, end = (None, None) if month is None else month_bounds(month)
    with transaction(session):
        rows = TransactionRepository(session).monthly_totals(start, end)

    by_month: dict[str, list] = {}
    for label, kind, category, signed, count in rows:
        by_month.setdefault(label, []).append((kind, category, signed, count))

    months = []
    for label in sorted(by_month, reverse=True):
        groups = sorted(by_month[label])
        income = sum(signed for kind, _, signed, _ in groups if kind == INCOME)
        expense = sum(signed for kind, _, signed, _ in groups if kind == EXPENSE)  # negative
        months.append(MonthSummary(
            month=label,
            total_income=format_paise(income),
            total_expenses=format_paise(abs(expense)),
            net_balance=format_paise(income + expense),
            categories=tuple(CategoryTotal(category, kind, format_paise(abs(signed)), count)
                             for kind, category, signed, count in groups),
        ))
    return Summary(tuple(months))
