"""Groups C, D and duplicate normalization."""

import re

import pytest

from app.core.categories import CATEGORIES
from app.core.config import PROJECT_ROOT
from app.core.errors import SemanticValidationError
from app.services.classification import EXPENSE_RULES, INCOME_RULES, classify
from app.services.duplicates import normalize_for_duplicate
from app.services.semantics import check_semantics

EXPENSE_EXAMPLES = {
    "Uber": "Transport", "Uber Eats": "Food", "UBER-EATS order": "Food", "McDonald's": "Food",
    "McDonald\u2019s": "Food", "\uff35\uff22\uff25\uff32 ride": "Transport",
    "Monthly rent": "Rent", "Electricity bill": "Utilities", "Flight ticket": "Travel",
    "Train ticket for vacation": "Travel", "Train pass": "Transport",
    "Netflix subscription": "Entertainment", "Pharmacy purchase": "Health",
    "University tuition": "Education", "Amazon purchase": "Shopping",
    "Amazon Prime renewal": "Entertainment", "Rent-a-car for the weekend": "Travel",
    "Grocery shopping": "Food", "Metro card recharge": "Transport", "Mobile recharge": "Utilities",
    "Salary to cook": "Other", "Something unusual": "Other", "!!!": "Other",
    # whole words only
    "Current account fee": "Other", "Parent teacher gift": "Other", "Cabinet polish": "Other",
    "Business card printing": "Other", "Colander": "Other",
}
INCOME_EXAMPLES = {
    "Monthly salary": "Salary", "Freelance payment": "Business & Freelance",
    "Uber driver payout": "Business & Freelance", "Rental income": "Rental Income",
    "Rent received from tenant": "Rental Income", "Dividend received": "Investment",
    "Amazon refund": "Refund", "Salary reimbursement": "Refund", "Uber": "Other",
    "Unknown income": "Other", "McDonald's": "Other",
}


@pytest.mark.parametrize("text,category", EXPENSE_EXAMPLES.items())
def test_expense(text, category):
    assert classify(text, "expense") == category


@pytest.mark.parametrize("text,category", INCOME_EXAMPLES.items())
def test_income(text, category):
    check_semantics(text, "income")
    assert classify(text, "income") == category


@pytest.mark.parametrize("kind,rules", [("expense", EXPENSE_RULES), ("income", INCOME_RULES)])
def test_every_category_reachable_and_registered(kind, rules):
    assert {category for category, _ in rules} | {"Other"} == set(CATEGORIES[kind])


@pytest.mark.parametrize("text", [
    "Rent", "RENT", "Monthly rent payment", "House rent for October", "Electricity bill",
    "Car loan EMI", "Insurance premium", "Water bill"])
def test_expense_obligation_as_income_is_rejected(text):
    with pytest.raises(SemanticValidationError) as caught:
        check_semantics(text, "income")
    assert caught.value.code == "SEMANTIC_VALIDATION_ERROR"
    check_semantics(text, "expense")


@pytest.mark.parametrize("text", [
    "Rental income", "Income from rent", "Rent from tenant", "Uber driver payout", "Amazon refund",
    "Electricity bill refund", "Current account credit", "Tuition fee received from student",
    "Loan repayment from friend", "Rent for flat from tenant", "Transfer from friend", "Netflix", "Uber"])
def test_income_accepted(text):
    check_semantics(text, "income")


@pytest.mark.parametrize("text", ["Salary to cook", "Income tax payment", "Refund to customer"])
def test_income_words_allowed_on_expenses(text):
    check_semantics(text, "expense")


@pytest.mark.parametrize("text,accepted", [
    ("Rent", False), ("Monthly rent payment", False), ("Rental income", True), ("Rent received", True),
    ("Flatmate rent share", True), ("Flatmate's rent share", True), ("Rent share from Asha", True),
    ("Rent reimbursement", True), ("Electricity bill", False), ("Electricity bill reimbursement", True),
    ("Tuition fee received from student", True), ("Loan repayment from friend", True),
    ("Uber driver payout", True), ("Amazon refund", True),
    ("Paid rent to flatmate", False), ("My rent share", False), ("Flatmate electricity bill", False),
])
def test_reimbursement_and_shared_expense_income(text, accepted):
    if accepted:
        check_semantics(text, "income")
    else:
        with pytest.raises(SemanticValidationError):
            check_semantics(text, "income")


def test_duplicate_normalization_is_conservative():
    same = normalize_for_duplicate
    assert same("  UBER  \t RIDE  ") == same("uber ride")
    assert same("McDonald\u2019s") == same("McDonald's")
    assert same("Uber-Ride") != same("Uber Ride")
    assert same("McDonalds") != same("McDonald's")
    assert same("Ride!") != same("Ride")


def test_seed_data_agrees_with_the_rules():
    """Every auto-tagged seed row is what the classifier would produce."""
    rows = re.findall(r"\(\s*(\d+), '((?:[^']|'')*)',\s*-?[\d.]+, '(\w+)',\s*'([^']+)',\s*(\d),",
                      (PROJECT_ROOT / "seed_data.sql").read_text(encoding="utf-8"))
    assert len(rows) == 51
    mismatches = []
    for number, text, kind, category, auto in rows:
        text = text.replace("''", "'")
        check_semantics(text, kind)
        assert category in CATEGORIES[kind]
        if auto == "1" and classify(text, kind) != category:
            mismatches.append((number, text, category, classify(text, kind)))
    assert mismatches == []
