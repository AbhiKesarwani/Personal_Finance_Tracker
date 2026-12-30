"""Deterministic keyword classification.

Precedence, per direction: rules are checked from top to bottom and the first rule
with a whole-word match wins. The first block holds specific phrases that must beat
the general keywords below it. No match gives Other.
"""

from app.core.categories import EXPENSE, INCOME, OTHER
from app.services.text import contains, words

Rules = tuple[tuple[str, tuple[str, ...]], ...]

EXPENSE_RULES: Rules = (
    # specific phrases
    ("Food", ("uber eats", "ubereats")),
    ("Travel", ("rent a car", "car rental", "train ticket", "train tickets",
                "flight ticket", "flight tickets", "hotel booking")),
    ("Entertainment", ("amazon prime", "prime video", "movie ticket", "movie tickets",
                       "concert ticket", "concert tickets")),
    ("Utilities", ("electricity bill", "water bill", "gas bill", "phone bill",
                   "mobile bill", "mobile recharge", "broadband bill", "internet bill")),
    ("Transport", ("metro card", "parking fee")),
    # general keywords
    ("Rent", ("rent",)),
    ("Utilities", ("electricity", "broadband", "internet", "wifi")),
    ("Food", ("mcdonalds", "kfc", "swiggy", "zomato", "restaurant", "grocery", "groceries",
              "food", "pizza", "breakfast", "lunch", "dinner", "coffee", "cafe")),
    ("Transport", ("uber", "ola", "lyft", "rapido", "taxi", "cab", "metro", "bus", "train",
                   "fuel", "petrol", "diesel", "parking", "toll")),
    ("Travel", ("flight", "flights", "airfare", "hotel", "airbnb", "vacation")),
    ("Health", ("pharmacy", "medicine", "medicines", "hospital", "doctor", "clinic",
                "dentist", "dental", "gym")),
    ("Education", ("tuition", "university", "college", "school", "course", "exam")),
    ("Entertainment", ("netflix", "spotify", "hotstar", "cinema", "movie", "movies", "concert")),
    ("Shopping", ("amazon", "flipkart", "myntra", "shopping", "laptop", "headphones",
                  "clothes", "clothing", "shoes")),
)

INCOME_RULES: Rules = (
    # specific phrases
    ("Refund", ("refund", "refunded", "cashback", "reimbursement", "reimbursed")),
    ("Rental Income", ("rental income", "rent income", "income from rent", "rent received",
                       "received rent", "rent collected", "rent from", "tenant")),
    ("Business & Freelance", ("driver payout",)),
    # general keywords
    ("Salary", ("salary", "payroll", "paycheck")),
    ("Business & Freelance", ("freelance", "freelancing", "consulting", "invoice", "payout",
                              "client payment", "business")),
    ("Investment", ("dividend", "dividends", "interest", "capital gain", "capital gains",
                    "mutual fund")),
)

_RULES = {EXPENSE: EXPENSE_RULES, INCOME: INCOME_RULES}


def classify(description: str, transaction_type: str) -> str:
    text = words(description)
    return next((category for category, phrases in _RULES[transaction_type]
                 if contains(text, phrases)), OTHER)
