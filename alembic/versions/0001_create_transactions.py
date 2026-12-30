"""Create the transactions table.

Written as literal SQL so the schema is exactly the assignment's, plus the approved
named constraints. Migrations do not import application code: history must not change
when the model does.

Revision ID: 0001
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""\
CREATE TABLE transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL,
    amount REAL NOT NULL,
    transaction_type TEXT NOT NULL,
    category TEXT,
    auto_tagged BOOLEAN NOT NULL DEFAULT 1,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_transactions_type_valid CHECK (transaction_type IN ('income', 'expense')),
    CONSTRAINT ck_transactions_income_positive CHECK (transaction_type <> 'income' OR amount > 0),
    CONSTRAINT ck_transactions_expense_negative CHECK (transaction_type <> 'expense' OR amount < 0),
    CONSTRAINT ck_transactions_amount_real CHECK (typeof(amount) = 'real'),
    CONSTRAINT ck_transactions_amount_range CHECK (amount >= -999999999.99 AND amount <= 999999999.99),
    CONSTRAINT ck_transactions_auto_tagged_bool CHECK (auto_tagged IN (0, 1))
)""")
    op.execute("CREATE INDEX ix_transactions_timestamp ON transactions (timestamp)")


def downgrade() -> None:
    op.drop_index("ix_transactions_timestamp", table_name="transactions")
    op.drop_table("transactions")
