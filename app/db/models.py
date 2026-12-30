"""Production model. The migration in alembic/versions is the source of the real schema;
tests verify that both describe the same table."""

from datetime import datetime

from sqlalchemy import REAL, Boolean, CheckConstraint, Index, Integer, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.types import UtcTimestamp

# Name -> SQL. Constraint names are part of the schema contract.
CHECK_CONSTRAINTS = {
    "ck_transactions_type_valid": "transaction_type IN ('income', 'expense')",
    "ck_transactions_income_positive": "transaction_type <> 'income' OR amount > 0",
    "ck_transactions_expense_negative": "transaction_type <> 'expense' OR amount < 0",
    "ck_transactions_amount_real": "typeof(amount) = 'real'",
    "ck_transactions_amount_range": "amount >= -999999999.99 AND amount <= 999999999.99",
    "ck_transactions_auto_tagged_bool": "auto_tagged IN (0, 1)",
}


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    __tablename__ = "transactions"

    # Do not set nullable=True to mimic the migration's DDL: SQLAlchemy then refuses
    # multi-row inserts. A rowid primary key is never NULL either way.
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[float] = mapped_column(REAL, nullable=False)
    transaction_type: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    auto_tagged: Mapped[bool] = mapped_column(
        Boolean(create_constraint=False), nullable=False, default=True, server_default=text("1")
    )
    timestamp: Mapped[datetime] = mapped_column(
        UtcTimestamp, nullable=True, server_default=text("CURRENT_TIMESTAMP")
    )

    __table_args__ = (
        *(CheckConstraint(sql, name=name) for name, sql in CHECK_CONSTRAINTS.items()),
        Index("ix_transactions_timestamp", "timestamp"),
        {"sqlite_autoincrement": True},
    )
