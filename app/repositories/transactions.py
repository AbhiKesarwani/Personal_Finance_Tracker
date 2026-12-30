"""All SQL for transactions. Never begins, commits or rolls back."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import Integer, String, cast, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.categories import OTHER
from app.db.models import Transaction

_PAISE = cast(func.round(Transaction.amount * 100), Integer)
_CATEGORY = func.coalesce(Transaction.category, OTHER)
_MONTH = func.substr(Transaction.timestamp, 1, 7, type_=String)


def _within(query, start: datetime | None, end: datetime | None):
    if start is not None:
        query = query.where(Transaction.timestamp >= start)
    if end is not None:
        query = query.where(Transaction.timestamp < end)
    return query


class TransactionRepository:
    def __init__(self, session: Session):
        self.session = session

    def add(self, row: Transaction) -> None:
        self.session.add(row)
        self.session.flush()  # assigns the id

    def get(self, transaction_id: int) -> Transaction | None:
        return self.session.get(Transaction, transaction_id)

    def delete(self, row: Transaction) -> None:
        self.session.delete(row)
        self.session.flush()

    def set_manual_category(self, row: Transaction, category: str) -> None:
        row.category, row.auto_tagged = category, False
        self.session.flush()

    def find(self, *, start=None, end=None, transaction_type: str | None = None,
             category: str | None = None) -> Sequence[Transaction]:
        query = _within(select(Transaction), start, end)
        if transaction_type is not None:
            query = query.where(Transaction.transaction_type == transaction_type)
        if category is not None:
            query = query.where(_CATEGORY == category)
        return self.session.scalars(
            query.order_by(Transaction.timestamp.desc(), Transaction.id.desc())).all()

    def duplicate_candidates(self, now: datetime, window_seconds: int,
                             signed_paise: int) -> Sequence[Transaction]:
        """Same paise and 0 <= age < window. The timestamp index narrows the search."""
        return self.session.scalars(
            select(Transaction).where(
                Transaction.timestamp > now - timedelta(seconds=window_seconds),
                Transaction.timestamp <= now,
                _PAISE == signed_paise,
            ).order_by(Transaction.id)).all()

    def monthly_totals(self, start=None, end=None) -> list[tuple[str, str, str, int, int]]:
        """(month, transaction_type, category, signed paise, count) per group.

        Rows without a timestamp (possible only through raw SQL) belong to no month.
        """
        keys = (_MONTH, Transaction.transaction_type, _CATEGORY)
        base = _within(select(*keys).where(Transaction.timestamp.is_not(None)), start, end)
        try:
            return [tuple(r) for r in self.session.execute(
                base.add_columns(func.sum(_PAISE), func.count()).group_by(*keys))]
        except OperationalError as exc:
            if "integer overflow" not in str(exc.orig):
                raise
        totals: dict[tuple, list[int]] = {}  # Python integers cannot overflow
        for month, kind, category, paise in self.session.execute(base.add_columns(_PAISE)):
            entry = totals.setdefault((month, kind, category), [0, 0])
            entry[0] += paise
            entry[1] += 1
        return [(*key, total, count) for key, (total, count) in totals.items()]
