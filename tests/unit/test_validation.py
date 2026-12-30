"""Group B: descriptions, types, categories and months."""

from datetime import datetime, timezone

import pytest

from app.core.categories import ALL_CATEGORIES, CATEGORIES
from app.core.errors import ValidationError
from app.core.validation import (month_bounds, validate_category, validate_description,
                                 validate_id, validate_transaction_type)


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def code_of(call):
    with pytest.raises(ValidationError) as caught:
        call()
    return caught.value.code


@pytest.mark.parametrize("value", ["", "   ", "\t\n\u00a0\u3000", None, 5, "bad \ud800", "x" * 256])
def test_invalid_descriptions(value):
    assert code_of(lambda: validate_description(value)) == "INVALID_DESCRIPTION"


def test_description_trimmed_and_preserved():
    assert validate_description("  McDonald\u2019s,  MG-Road! ") == "McDonald\u2019s,  MG-Road!"
    assert len(validate_description("  " + "x" * 255 + "  ")) == 255


@pytest.mark.parametrize("value", ["Income", "EXPENSE", "transfer", "", None, 1])
def test_invalid_types(value):
    assert code_of(lambda: validate_transaction_type(value)) == "INVALID_TRANSACTION_TYPE"


def test_category_registry():
    assert len(CATEGORIES["expense"]) == 10 and len(CATEGORIES["income"]) == 6
    assert len(ALL_CATEGORIES) == 15  # Other is shared
    for kind, labels in CATEGORIES.items():
        assert all(validate_category(label, kind) == label for label in labels)
    assert validate_category("Food") == "Food" and validate_category("Salary") == "Salary"


@pytest.mark.parametrize("value,kind", [
    ("food", None), ("Groceries", None), ("", None), (None, None),
    ("Food", "income"), ("Salary", "expense")])
def test_invalid_categories(value, kind):
    assert code_of(lambda: validate_category(value, kind)) == "INVALID_CATEGORY"


@pytest.mark.parametrize("value,start,end", [
    ("2026-11", utc(2026, 11, 1), utc(2026, 12, 1)),
    ("2026-12", utc(2026, 12, 1), utc(2027, 1, 1)),
    ("0001-01", utc(1, 1, 1), utc(1, 2, 1)),
    ("9999-12", utc(9999, 12, 1), None),
])
def test_month_bounds(value, start, end):
    assert month_bounds(value) == (start, end)


@pytest.mark.parametrize("value", ["2026-00", "2026-13", "26-12", "2026-1", "2026-12-01",
                                   "2026-12\n", " 2026-12", "0000-01", "december", "", None])
def test_invalid_months(value):
    assert code_of(lambda: month_bounds(value)) == "INVALID_MONTH"


@pytest.mark.parametrize("value", [0, -1, 2**63, True, "1", 1.0, None])
def test_invalid_ids(value):
    assert code_of(lambda: validate_id(value)) == "INVALID_INPUT"
