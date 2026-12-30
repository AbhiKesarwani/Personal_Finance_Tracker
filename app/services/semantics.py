"""Reject an expense obligation entered as income.

Narrow rules: only the listed obligations are rejected, and only for income.
A listed exception wins. Anything else is accepted; rules cannot infer all intent.
"""

from app.core.categories import INCOME
from app.core.errors import SemanticValidationError
from app.services.text import contains, words

INCOME_EXCEPTIONS = (
    "refund", "refunded", "cashback", "reimbursement", "reimbursed",
    "rental income", "rent income", "income from rent", "rent received", "received rent",
    "rent collected", "rent from", "tenant",
    # someone paying their part of shared rent; a bare "flatmate" would be too broad
    "flatmate rent share", "flatmates rent share", "roommate rent share", "roommates rent share",
    "rent share from",
)
EXPENSE_OBLIGATIONS = (
    "rent", "electricity bill", "water bill", "gas bill", "phone bill", "mobile bill",
    "broadband bill", "internet bill", "emi", "insurance premium",
)  # deliberately absent: "tuition fee" and "loan repayment" can be genuine income


def check_semantics(description: str, transaction_type: str) -> None:
    if transaction_type != INCOME:
        return
    text = words(description)
    if contains(text, INCOME_EXCEPTIONS):
        return
    if contains(text, EXPENSE_OBLIGATIONS):
        raise SemanticValidationError("This description is an expense and cannot be recorded as income")
