# Phase 02 Report: Production Database Foundation

Date: 30 December 2026. Deadline: 1 January 2027.

## A. Executive summary

**Status: COMPLETE.** DB01 to DB15 pass on Linux. Phase 03 has not been started.

Findings:

1. Declaring `id` nullable in the model (to mimic the assignment DDL) broke multi-row inserts on SQLAlchemy 2.1, although single inserts and `alembic check` passed. Caught by tests and fixed.
2. `alembic check` sees neither `CHECK` constraints nor `AUTOINCREMENT`. Separate tests cover both.
3. The composite duplicate index would have made the lookup about 7,000 times slower. Not added.
4. If setup runs `alembic upgrade head` before the seed script, no sample data is ever loaded (order recorded for the setup scripts).

Remaining risks:

- About two days remain; classification, API, SDK, frontend and scripts are not built.
- Windows is untested.
- Seed data ends on 29 December 2026. From January the "current month" is empty, so the dashboard should default to the latest month with data.
- Port 8000 is still occupied by another project's container; it was not touched.

## B. Section J decisions

| Item | Proposed change | Original decision | Recommendation | Affects | Approval | Disposition |
|---|---|---|---|---|---|---|
| AM-01 | Database amount range | sign and REAL checks only | add | schema | yes | **Applied** (A01) |
| J1 | Accept JSON number precision limit | no silent rounding | document | API contract, business rule | yes | **Applied** (A02) |
| J2 | Response amounts absolute | two-decimal strings, sign unspecified | keep absolute, as the PDF says | API contract | yes | **Pending** (Phase 04) |
| J3 | Field `transaction_type`, not `type` | PDF says `type` | keep `transaction_type` | API contract, SDK | yes | **Pending** (Phase 04) |
| J4 | Generator from PyPI with bundled Java | official generator CLI | PyPI | dev dependencies | yes | **Pending** (SDK phase). A03 covers installation only |
| J5 | Reject blank descriptions, unknown fields, `007`, `+5`, `.5`; description length limit | canonical strings; rest unspecified | reject as listed; decide on a length limit | API, business rules | yes | **Pending** (Phase 03/04) |
| J6 | Validate categories on reclassify and filter | category list, validation unspecified | validate against the type's list | API, business rules | yes | **Pending** (Phase 03) |

None blocks Phase 02: the database stores signed amounts and accepts any category text.

Optional, newly noted: the schema allows a NULL or malformed `timestamp` from raw SQL, and such rows are missed by month queries. A format check could be added by migration; not applied.

## C. Files

| File | Purpose |
|---|---|
| `app/core/config.py` | typed settings and path rules |
| `app/core/clock.py` | injectable UTC clock |
| `app/db/types.py` | UTC timestamp column type |
| `app/db/models.py` | transaction model and constraints |
| `app/db/session.py` | engine, sessions, `get_db`, `begin_immediate`, WAL, busy detection |
| `app/db/autogenerate.py` | one Alembic comparison rule for `id` |
| `app/__init__.py`, `app/core/__init__.py`, `app/db/__init__.py` | package markers |
| `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/0001_create_transactions.py` | migrations |
| `seed_data.sql`, `scripts/seed_database.py` | sample data and safe loader |
| `data/sample_finance.db` | sample database |
| `tests/` (`conftest.py`, `unit/`, `integration/`), `pytest.ini` | production tests |
| `requirements.txt`, `requirements-dev.txt`, `.env.example` | dependencies and documented overrides |
| `spikes/indexes/explain_indexes.py` | index evidence |
| `docs/architecture.md`, `docs/decisions.md`, this report | V2.1 documentation |
| `.gitignore` | ignores the assignment PDF (Phase 01 checkpoint) |

Pinned: alembic 1.20.1, fastapi 0.170.3, pydantic 2.14.4, SQLAlchemy 2.1.10; dev: httpx 0.29.0, pytest 9.2.0. Uvicorn is left out until there is a server to run.

## D. Actual schema

Retrieved from `sqlite_master` in `data/sample_finance.db`:

```sql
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
)
CREATE INDEX ix_transactions_timestamp ON transactions (timestamp)
```

`PRAGMA table_info`: the seven columns, with `REAL` amount and `TIMESTAMP` timestamp. `PRAGMA index_list`: `ix_transactions_timestamp` only. `alembic_version` and `sqlite_sequence` are infrastructure tables.

## E. Migration verification

Run on a temporary database (`alembic -x db=<temp> ...`), all exit 0:

| Command | Result |
|---|---|
| `upgrade head` | table and index created |
| `current` | `0001 (head)` |
| `downgrade base` | table and index removed |
| `upgrade head` | recreated identically (tested) |
| `check` | `No new upgrade operations detected.` |

Also tested: running from another directory; a failed upgrade leaves nothing behind; `current` and `check` work while a writer holds the lock; a dropped index is still reported as drift. No existing database was downgraded.

## F. Integrity evidence

- Constraints (raw SQL): both maxima and `0.01` accepted; zero, wrong sign, unknown type, NULL required fields, NaN, both infinities, out-of-range, non-numeric text, blob and bad booleans rejected, also on update. Ids are not reused.
- Accepted by design: numeric text and integers (converted to REAL), three decimals, empty description, NULL or malformed timestamp.
- Timestamps: application and database-default values stored as `YYYY-MM-DD HH:MM:SS`, microseconds truncated, offsets converted to UTC, naive values rejected on write and in filters, November/December/January boundaries lose no rows.
- Sessions: ordinary reads emit `BEGIN DEFERRED`; `begin_immediate` takes the lock immediately and does not persist on the pooled connection; readers are not blocked; busy timeout raises a recognized error and the session recovers; `get_db` leaves no lock after success, forgotten commit or exception; WAL and timeouts verified.
- Locking primitive: 20 threads, 5 rounds, check-then-insert under `begin_immediate` inserted one row each round. **This is not duplicate protection**, which is Phase 03.

## G. Sample database

| Item | Value |
|---|---|
| Path | `data/sample_finance.db` |
| Size | 24,576 bytes |
| SHA-256 | `6a84e7e855f2f36b3a45b1bf77885df0f4ff64c3d9f5211ade51dd407828b021` |
| Transactions | 51 (3 manual overrides), 2026-10-01 to 2026-12-29 |
| Categories | all 10 expense and all 6 income |
| Revision | `0001` |
| Integrity | `ok`; journal mode `delete`; no sidecar files; a copy opens alone |

| Month | Rows | Income | Expenses | Net |
|---|---|---|---|---|
| 2026-10 | 16 | 104750.75 | 50568.50 | 54182.25 |
| 2026-11 | 17 | 103299.00 | 134667.60 | -31368.60 |
| 2026-12 | 18 | 139039.60 | 37618.75 | 101420.85 |

Rebuild: `python scripts/seed_database.py --sample --overwrite`. A test compares a fresh build with the committed file row for row. Two extra builds here were byte-identical to it; this was not checked across machines or SQLite versions.

Loader safety (tested): existing, emptied and unseeded databases are never seeded; user rows are kept; empty, foreign and corrupt files are untouched; a failed seed leaves no file; leftover WAL files block creation; a file appearing mid-run is not replaced.

## H. Test results

Phase 02 production tests (`python -m pytest`): **92 passed, 0 failed**.

| File | Tests |
|---|---|
| `unit/test_config.py` | 12 |
| `integration/test_migration.py` | 10 |
| `integration/test_constraints.py` | 29 |
| `integration/test_timestamps.py` | 9 |
| `integration/test_sessions.py` | 13 |
| `integration/test_seed.py` | 19 |

Passed in `env/`, in five consecutive repeats, and in fresh Python 3.11.15 and 3.12.3 environments built from `requirements-dev.txt`. One warning: Starlette's test client prefers `httpx2`.

Phase 01 regression (separate): 99/99 spike tests, 33/33 protected concurrency runs, 33/33 live SDK checks, on 3.12.

Failures during development: (1) 4 tests failed on the nullable `id`; (2) removing it made `alembic check` report drift; (3) the first comparison rule was overwritten by Alembic's own, fixed with last priority.

## I. Acceptance gates

| Gate | Result | Evidence |
|---|---|---|
| DB01 configuration | PASS | unit tests |
| DB02 engine and sessions | PASS | session tests |
| DB03 schema | PASS | section D |
| DB04 constraints | PASS | constraint tests |
| DB05 migration | PASS | section E |
| DB06 downgrade and re-upgrade | PASS | section E |
| DB07 timestamps | PASS | timestamp tests |
| DB08 WAL, busy, immediate | PASS | session tests |
| DB09 seed SQL | PASS | seed tests |
| DB10 loader safety | PASS | seed tests |
| DB11 sample database | PASS | section G |
| DB12 production tests | PASS | 92/92 |
| DB13 Phase 01 regression | PASS | section H |
| DB14 documentation | PASS | V2.1 in `docs/` |
| DB15 scope | PASS | no classifier, money validation, duplicate service, endpoints, SDK or frontend |

## J. Deviations

No material deviation. Implementation details chosen: literal-SQL migration with the type check as a named table constraint; model `id` NOT NULL with a comparison rule; pool of 20 plus 20; `check_same_thread=False`; relative paths resolve against the project root; `alembic` itself does not switch to WAL; the loader requires an explicit target.

## K. Git status

- Branch `main`; nothing pushed, no remote.
- Commits: `chore: validate architecture and establish technical foundation`, then `feat: implement validated SQLite database foundation` (this work).
- Untracked: the empty placeholder files for later phases, left uncommitted.
- Ignored: assignment PDF, `env/`, generated spike SDK and schema, databases other than the sample.
- No runtime database was created in the project.

## L. Phase 03 readiness

Ready: model, sessions, `begin_immediate`, clock, timestamp type, busy detection, seed data.

Not built: money validation, classifier, duplicate detection, repositories, transaction service.

For Phase 03: decide J5 and J6; check that the classifier reproduces the category of every `auto_tagged` seed row; repeat the 20-request concurrency test against the real service.
