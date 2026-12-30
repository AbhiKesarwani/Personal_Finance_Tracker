"""The only definition of transaction types and categories."""

INCOME = "income"
EXPENSE = "expense"
TRANSACTION_TYPES = (INCOME, EXPENSE)
OTHER = "Other"

CATEGORIES: dict[str, tuple[str, ...]] = {
    EXPENSE: ("Food", "Transport", "Travel", "Rent", "Utilities", "Shopping",
              "Entertainment", "Health", "Education", OTHER),
    INCOME: ("Salary", "Business & Freelance", "Investment", "Rental Income", "Refund", OTHER),
}
ALL_CATEGORIES = tuple(dict.fromkeys(CATEGORIES[EXPENSE] + CATEGORIES[INCOME]))
