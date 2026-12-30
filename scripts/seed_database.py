#!/usr/bin/env python
"""Initialize a FinTrack database.

  python scripts/seed_database.py --runtime          configured runtime database
  python scripts/seed_database.py --database PATH    a specific database
  python scripts/seed_database.py --sample           data/sample_finance.db

A database is seeded ONLY when this command creates the file. An existing database
is never seeded, even if it is empty; only pending migrations are applied to it.
Relative paths are relative to the project root.
"""

import argparse
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command
from alembic.config import Config
from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import (PROJECT_ROOT, SAMPLE_DATABASE_PATH, get_settings,
                             resolve_database_path)
from app.db.session import BEGIN_MODE_OPTION, create_db_engine, enable_wal

SEED_FILE = PROJECT_ROOT / "seed_data.sql"
SIDECARS = ("-wal", "-shm", "-journal")


class SeedError(Exception):
    pass


def migrate(database: Path) -> None:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.attributes["database_path"] = database
    command.upgrade(config, "head")


def load_seed(database: Path, seed_file: Path) -> int:
    """Run the single seed statement in one transaction; any error rolls it back."""
    engine = create_db_engine(database)
    try:
        with engine.connect() as connection:
            connection = connection.execution_options(**{BEGIN_MODE_OPTION: "IMMEDIATE"})
            with connection.begin():
                return connection.exec_driver_sql(seed_file.read_text(encoding="utf-8")).rowcount
    finally:
        engine.dispose()


def require_fintrack_database(database: Path) -> None:
    """Refuse to add tables to anything that is not already an Alembic-managed database."""
    if database.stat().st_size == 0:
        raise SeedError(f"{database} is an empty file. It was not touched; delete it "
                        "yourself if you want a new seeded database.")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"alembic_version", "transactions"} <= tables:
        raise SeedError(f"{database} is not a FinTrack database. It was not touched.")


def publish(built: Path, target: Path, replace: bool) -> None:
    """Move the finished file into place without overwriting one that appeared meanwhile."""
    if replace:
        os.replace(built, target)
        return
    try:
        os.link(built, target)  # atomic, fails if target exists
    except FileExistsError:
        raise SeedError(f"{target} appeared during initialization. It was not touched.") from None
    except OSError:  # filesystem without hard links
        if target.exists():
            raise SeedError(f"{target} appeared during initialization. It was not touched.") from None
        os.rename(built, target)


def initialize(target: Path, *, portable: bool = False, replace: bool = False,
               seed_file: Path = SEED_FILE) -> int | None:
    """Create and seed `target`, returning the row count; None if it already existed.

    portable=True keeps the rollback journal (single self-contained file).
    replace=True rebuilds an existing file and is for the sample database only.
    """
    stale = [target.name + s for s in SIDECARS if target.with_name(target.name + s).exists()]
    if target.exists() and not replace:
        require_fintrack_database(target)
        migrate(target)
        return None
    if stale:
        raise SeedError(f"leftover SQLite files {stale} in {target.parent}; refusing to continue.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".init-") as workdir:
        built = Path(workdir) / target.name
        migrate(built)
        rows = load_seed(built, seed_file)
        if not portable:
            engine = create_db_engine(built)
            try:
                enable_wal(engine)
            finally:
                engine.dispose()
        publish(built, target, replace)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--runtime", action="store_true", help="the configured runtime database")
    group.add_argument("--database", metavar="PATH", help="a specific database file")
    group.add_argument("--sample", action="store_true", help="the committed sample database")
    parser.add_argument("--overwrite", action="store_true", help="with --sample only: rebuild it")
    args = parser.parse_args(argv)
    if args.overwrite and not args.sample:
        parser.error("--overwrite is only allowed with --sample")
    try:
        if args.sample:
            target = SAMPLE_DATABASE_PATH
            # A zero-byte file is a placeholder with nothing to lose.
            replace = args.overwrite or (target.exists() and target.stat().st_size == 0)
        else:
            target = resolve_database_path(args.database) if args.database else get_settings().database_path
            replace = False
            if args.database and target == SAMPLE_DATABASE_PATH:
                raise SeedError("use --sample for the sample database")
        rows = initialize(target, portable=args.sample, replace=replace)
    except (SeedError, ValueError, OSError, sqlite3.Error, SQLAlchemyError, CommandError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if rows is None:
        print(f"Existing database left as is (schema up to date, no seed data added): {target}")
    else:
        print(f"Created {target} with {rows} sample transactions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
