"""Transaction use cases. This layer owns the database transaction.

Each method starts from an idle Session and leaves it idle: committed on success,
rolled back on any failure.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timezone

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.categories import OTHER
from app.core.clock import Clock, utc_now
from app.core.errors import DatabaseBusyError, DuplicateTransactionError, TransactionNotFoundError
from app.core.money import apply_sign, format_paise, from_storage, parse_amount, to_storage
from app.core.validation import (month_bounds, validate_category, validate_description,
                                 validate_id, validate_transaction_type)
from app.db.models import Transaction
from app.db.session import begin_immediate, is_busy_error
from app.repositories.transactions import TransactionRepository
from app.services.classification import classify
from app.services.duplicates import normalize_for_duplicate
from app.services.results import TransactionResult
from app.services.semantics import check_semantics


@contextmanager
def transaction(session: Session, *, write: bool = False) -> Iterator[None]:
    if session.in_transaction():
        raise RuntimeError("the session is already in a transaction")
    try:
        if write:
            begin_immediate(session)
        yield
        session.commit()
    except OperationalError as exc:
        session.rollback()
        if is_busy_error(exc):
            raise DatabaseBusyError("The database is busy; please retry") from exc
        raise
    except BaseException:
        session.rollback()
        raise


def _result(row: Transaction) -> TransactionResult:
    return TransactionResult(
        id=row.id, description=row.description,
        amount=format_paise(abs(from_storage(row.amount))),
        transaction_type=row.transaction_type, category=row.category or OTHER,
        auto_tagged=bool(row.auto_tagged), timestamp=row.timestamp)


class TransactionService:
    def __init__(self, session: Session, *, clock: Clock = utc_now,
                 duplicate_window_seconds: int = 60):
        self.session = session
        self.clock = clock
        self.window = duplicate_window_seconds
        self.repository = TransactionRepository(session)

    def create_transaction(self, description: object, amount: object,
                           transaction_type: object) -> TransactionResult:
        # Everything that needs no database happens before the write lock.
        kind = validate_transaction_type(transaction_type)
        text = validate_description(description)
        paise = apply_sign(parse_amount(amount), kind)
        check_semantics(text, kind)
        category = classify(text, kind)
        wanted = normalize_for_duplicate(text)

        with transaction(self.session, write=True):
            now = self.clock()  # read only after the lock is held
            if now.utcoffset() is None:
                raise ValueError("clock must return an aware datetime")
            now = now.astimezone(timezone.utc).replace(microsecond=0)
            for row in self.repository.duplicate_candidates(now, self.window, paise):
                if normalize_for_duplicate(row.description) == wanted:
                    raise DuplicateTransactionError(
                        "A matching transaction was recorded moments ago",
                        details={"existing_id": row.id, "window_seconds": self.window})
            row = Transaction(description=text, amount=to_storage(paise), transaction_type=kind,
                              category=category, auto_tagged=True, timestamp=now)
            self.repository.add(row)
            result = _result(row)
        return result  # reached only after a successful commit

    def list_transactions(self, *, month: object = None, transaction_type: object = None,
                          category: object = None) -> list[TransactionResult]:
        start, end = (None, None) if month is None else month_bounds(month)
        kind = None if transaction_type is None else validate_transaction_type(transaction_type)
        label = None if category is None else validate_category(category, kind)
        with transaction(self.session):
            return [_result(row) for row in self.repository.find(
                start=start, end=end, transaction_type=kind, category=label)]

    def get_transaction(self, transaction_id: object) -> TransactionResult:
        identifier = validate_id(transaction_id)
        with transaction(self.session):
            return _result(self._require(identifier))

    def reclassify_transaction(self, transaction_id: object, category: object) -> TransactionResult:
        identifier = validate_id(transaction_id)
        validate_category(category)
        with transaction(self.session, write=True):
            row = self._require(identifier)
            label = validate_category(category, row.transaction_type)
            self.repository.set_manual_category(row, label)
            result = _result(row)
        return result

    def delete_transaction(self, transaction_id: object) -> None:
        identifier = validate_id(transaction_id)
        with transaction(self.session, write=True):
            self.repository.delete(self._require(identifier))

    def _require(self, transaction_id: int) -> Transaction:
        row = self.repository.get(transaction_id)
        if row is None:
            raise TransactionNotFoundError("Transaction not found", details={"id": transaction_id})
        return row
