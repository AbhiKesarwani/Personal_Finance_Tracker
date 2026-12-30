"""Alembic comparison rule. Imported by alembic/env.py; used only by check/autogenerate.

The assignment declares `id INTEGER PRIMARY KEY AUTOINCREMENT`, which SQLite reports
as nullable although a rowid can never be NULL. SQLAlchemy needs the model to say
NOT NULL (otherwise multi-row inserts fail). Ignore that one difference only.
"""

from alembic.autogenerate import comparators
from alembic.util import DispatchPriority


@comparators.dispatch_for("column", priority=DispatchPriority.LAST)  # after built-ins
def _ignore_rowid_nullability(autogen_context, alter_column_op, schema, table_name,
                              column_name, reflected_column, model_column):
    if (table_name, column_name) == ("transactions", "id"):
        alter_column_op.modify_nullable = None
