"""Alembic environment. Shares the path rules and engine setup with the application."""

from alembic import context

import app.db.autogenerate  # noqa: F401  (registers a comparison rule)
from app.core.config import get_settings, resolve_database_path
from app.db.models import Base
from app.db.session import BEGIN_MODE_OPTION, create_db_engine


def database_path():
    explicit = context.get_x_argument(as_dictionary=True).get("db") \
        or context.config.attributes.get("database_path")
    return resolve_database_path(explicit) if explicit else get_settings().database_path


def run_offline() -> None:
    context.configure(url="sqlite://", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_db_engine(path, get_settings().busy_timeout_ms)
    # Only upgrade/downgrade need the write lock; current/check must work beside readers.
    command = getattr(context.config.cmd_opts, "cmd", None)
    reading = command is not None and command[0].__name__ in {"current", "check", "history"}
    try:
        with engine.connect() as connection:
            if not reading:
                connection = connection.execution_options(**{BEGIN_MODE_OPTION: "IMMEDIATE"})
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                compare_type=True,
                compare_server_default=True,
                render_as_batch=True,
                transactional_ddl=True,  # a failed migration leaves nothing behind
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
