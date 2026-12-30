"""Group F: creation, listing, reclassification and deletion."""

from datetime import datetime, timedelta, timezone

import pytest

from app.core.errors import TransactionNotFoundError, ValidationError
from app.services.summary import get_summary
from app.services.transactions import TransactionService
from tests.conftest import INSERT, query

START = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture
def session(factory):
    with factory() as session:
        yield session


@pytest.fixture
def service(session):
    ticks = iter(range(10_000))
    return TransactionService(session, clock=lambda: START + timedelta(minutes=next(ticks), microseconds=7))


def stored(path):
    return query(path, "SELECT description, amount, transaction_type, category, auto_tagged, timestamp "
                       "FROM transactions ORDER BY id")


def test_create(service, db_path):
    result = service.create_transaction("  Uber Eats  ", "250", "expense")
    income = service.create_transaction("Mystery", 99.5, "income")
    assert (result.amount, result.category, result.auto_tagged, result.description) == (
        "250.00", "Food", True, "Uber Eats")
    assert (income.amount, income.category, income.auto_tagged) == ("99.50", "Other", True)
    assert result.timestamp == START  # aware, whole seconds
    assert stored(db_path) == [
        ("Uber Eats", -250.0, "expense", "Food", 1, "2026-12-01 00:00:00"),
        ("Mystery", 99.5, "income", "Other", 1, "2026-12-01 00:01:00")]


def test_results_survive_session_close(factory):
    with factory() as s:
        result = TransactionService(s).create_transaction("Uber", "1", "expense")
    assert result.category == "Transport" and result.timestamp.utcoffset() == timedelta(0)


def test_works_with_a_default_session_and_leaves_it_idle(engine):
    from sqlalchemy.orm import Session
    with Session(engine) as s:  # expire_on_commit=True
        service = TransactionService(s)
        created = service.create_transaction("Uber", "1", "expense")
        assert not s.in_transaction()
        assert service.get_transaction(created.id) == created
        assert service.list_transactions() == [created]
        assert not s.in_transaction()


def test_refuses_a_session_already_in_use(session):
    session.connection()
    with pytest.raises(RuntimeError, match="already in a transaction"):
        TransactionService(session).list_transactions()


def test_ordering(service, db_path):
    for name in ("a", "b"):
        query(db_path, INSERT, (name, -1.0, "expense", "Other", 1, "2026-11-05 00:00:00"))
    service.create_transaction("newest", "1", "expense")
    assert [t.description for t in service.list_transactions()] == ["newest", "b", "a"]


def test_filters(service, db_path):
    query(db_path, INSERT, ("old", -5.0, "expense", "Food", 1, "2026-11-30 23:59:59"))
    query(db_path, INSERT, ("blank", -6.0, "expense", None, 1, "2026-12-01 00:00:00"))
    service.create_transaction("McDonald's", "10", "expense")
    service.create_transaction("Salary", "100", "income")
    service.create_transaction("Gift", "3", "income")

    def names(**filters):
        return sorted(t.description for t in service.list_transactions(**filters))

    assert names(month="2026-11") == ["old"]
    assert names(month="2026-12") == ["Gift", "McDonald's", "Salary", "blank"]
    assert names(month="2027-01") == []
    assert names(transaction_type="income") == ["Gift", "Salary"]
    assert names(category="Food") == ["McDonald's", "old"]
    assert names(category="Other") == ["Gift", "blank"]  # NULL counts as Other
    assert names(category="Other", transaction_type="expense") == ["blank"]
    assert names(month="2026-12", transaction_type="expense", category="Food") == ["McDonald's"]
    for bad in ({"category": "Food", "transaction_type": "income"}, {"category": "Nope"},
                {"month": "2026-13"}, {"transaction_type": ""}):
        with pytest.raises(ValidationError):
            service.list_transactions(**bad)


def test_reclassify(service, session, db_path):
    created = service.create_transaction("Uber", "300", "expense")
    before = stored(db_path)[0]
    assert (created.category, created.auto_tagged) == ("Transport", True)
    updated = service.reclassify_transaction(created.id, "Travel")
    assert (updated.category, updated.auto_tagged) == ("Travel", False)
    assert stored(db_path) == [(*before[:3], "Travel", 0, before[5])]
    assert service.list_transactions()[0].category == "Travel"  # reads do not reclassify
    assert [c.category for c in get_summary(session).months[0].categories] == ["Travel"]


def test_reclassify_to_same_category_confirms_it(service):
    created = service.create_transaction("Uber", "1", "expense")
    assert service.reclassify_transaction(created.id, "Transport").auto_tagged is False


@pytest.mark.parametrize("category", ["Salary", "transport", "Nope", None])
def test_reclassify_invalid_category(service, db_path, category):
    created = service.create_transaction("Uber", "1", "expense")
    before = stored(db_path)
    with pytest.raises(ValidationError) as caught:
        service.reclassify_transaction(created.id, category)
    assert caught.value.code == "INVALID_CATEGORY" and stored(db_path) == before


@pytest.mark.parametrize("operation", [
    lambda s: s.get_transaction(99), lambda s: s.delete_transaction(99),
    lambda s: s.reclassify_transaction(99, "Food")])
def test_missing_transaction(service, session, operation):
    with pytest.raises(TransactionNotFoundError) as caught:
        operation(service)
    assert caught.value.code == "TRANSACTION_NOT_FOUND" and not session.in_transaction()


def test_delete(service, session):
    keep = service.create_transaction("Uber", "10", "expense")
    drop = service.create_transaction("McDonald's", "20", "expense")
    assert service.delete_transaction(drop.id) is None
    assert service.list_transactions() == [keep]
    assert get_summary(session).months[0].total_expenses == "10.00"
    with pytest.raises(TransactionNotFoundError):
        service.delete_transaction(drop.id)
