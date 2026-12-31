# Architecture Decision Records

Each record separates: **Requirement** (assignment), **Assumption** (approved engineering choice), **Optional**, and **Limitations**. Early measurements are in `spikes/`.

## ADR-01 Modular monolith
Status: approved.
- Requirement: FastAPI backend, React frontend, SQLite.
- Assumption: one process with layered modules; sync endpoints and sessions.
- Limitations: single host; one writer at a time.

## Architecture V2.1 amendments
Approved for Phase 02: A01 (database amount range), A02 (JSON number precision), A03 (regular SDK install), A04 (safe non-finite errors), A05 (Python 3.12 primary, 3.11 supported). See `architecture.md`.

Approved for Phase 03 (V2.2): the input, category, output, naming and setup-order decisions listed in `architecture.md`; they settle the items Phase 02 left pending.

## ADR-02 Rule-based classification
Status: implemented (Phase 03).
- Requirement: auto-categorize by description; `Rent` as income is a validation error; manual override.
- Assumption: deterministic phrases, whole words, explicit precedence. No ML or external APIs.
- Limitations: unknown descriptions become `Other`.

## ADR-03 REAL storage with integer-paise arithmetic
Status: approved, amended by A01 and A02; storage implemented.
- Requirement: `amount REAL`; expenses stored negative, displayed absolute.
- Assumption: `Decimal` parsing, integer paise for all arithmetic.
- Evidence: 2,000,002 values round-tripped with no mismatch; paise and SQL totals equal the Decimal reference.
- Limitations: `REAL` is not exact decimal storage. Accepted limitation (A02): JSON numbers are floats before validation, so `1.0000000000000000001` is accepted as `1.00`; strings are unaffected.
- A01: `CHECK (amount >= -999999999.99 AND amount <= 999999999.99)`. Without it `Infinity` is accepted and `CAST` of an oversized value silently saturates.

## ADR-04 Atomic duplicate protection
Status: implemented (Phase 03).
- Requirement: detect duplicates by amount, description and time window.
- Assumption: `BEGIN IMMEDIATE`, 60 s window, WAL, 5 s busy timeout, 503 on busy.
- Evidence: 33/33 protected runs gave 1 insert and 19 rejections. Without it, synchronized races inserted 20 rows.
- Limitations: serializes writers; WAL needs a local filesystem.

## ADR-05 UTC text timestamps at whole-second precision
Status: approved, implemented.
- Requirement: `timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP`; monthly summaries.
- Assumption: UTC months, injectable clock, custom SQLAlchemy type.
- Evidence: the default `DateTime` type lost a month-boundary row.
- Limitations: up to 1 s error in the duplicate window; months are UTC, not Indian Standard Time, so a transaction between 00:00 and 05:30 IST on the 1st counts in the previous month.

## ADR-06 Generated SDK
Status: approved, validated.
- Requirement: official OpenAPI Generator CLI, not handwritten.
- Assumption: string monetary schema, explicit operation IDs, `servers` set to port 8000.
- Evidence: live tests in `tests/sdk/`. In early trials a `str | float` union generated an `Amount` wrapper; a missing `servers` entry defaulted to port 80.
- Production (Phase 05): generated SDK committed in `finance_sdk/`; `scripts/generate_sdk.py --check` detects drift; live tests in `tests/sdk/`.
- The example sets `retries=False` so no write is resent automatically; SDK defaults are unchanged.
- Limitations: the generator calls OpenAPI 3.1 support beta.
- Recommendation (tooling): use the PyPI `[jdk4py]` distribution instead of the PDF's `npm install -g`, so no global install or system Java is needed.

## ADR-07 Cross-platform automation
Status: implemented (Phase 07).
- Shared Python helpers (`scripts/setup_app.py`, `scripts/launch.py`) behind thin `.bat`/`.sh` entry points, so most logic is testable on Linux.
- The assignment's sample runs the two servers one after the other, which would block; they run concurrently.
- Requirement: `setupdev.bat`, `runapplication.bat`.
- Optional: `.sh` equivalents and GitHub Actions.
- Limitations: verified on a Windows CI runner (commit `b4373ab`), not on a Windows desktop.

## ADR-08 Five-second frontend polling
Status: implemented (Phase 06); polling pauses while the tab is hidden.
- Optional: the assignment lists real-time updates as a bonus.
- Assumption: TanStack Query polling; no WebSockets.
- Limitations: up to 5 s stale.

## ADR-09 Separate sample and runtime databases
Status: implemented (Phase 02).
- Requirement: a SQLite sample database and `seed_data.sql`.
- Assumption: commit `data/sample_finance.db`; ignore runtime databases.
- Seeding happens only when the database file is new; no marker table and no destructive reseed.
- Limitations: the sample must be regenerated after schema changes.

## ADR-10 Literal-SQL migration with a narrow comparison rule
Status: implemented (Phase 02).
- Requirement: the assignment's table definition; Alembic migrations.
- Assumption: the migration is literal SQL; the model declares `id` NOT NULL; only that difference is ignored.
- Evidence: a model with a nullable `id` rejected multi-row inserts.
- Limitations: the model and migration are maintained separately; tests compare them.

## ADR-11 Shared-expense income (targeted correction)
Status: approved for Phase 04, implemented.
- Requirement: an expense obligation entered as income is rejected.
- Assumption: flatmate or roommate "rent share", and "rent share from", are incoming payments. Reimbursements were already accepted.
- Limitations: a bare "flatmate" is not an exception, so "Paid rent to flatmate" is still rejected. "coffee table" being classified as Food is an accepted limitation of keyword rules.

## ADR-12 HTTP layer choices
Status: implemented (Phase 04).
- The API's own `localhost` and `127.0.0.1` origins are allowed besides the frontend's, so Swagger UI works from either address.
- With a port override, the live schema lists that address first and `http://localhost:8000` second, so Swagger UI does not call whatever else holds port 8000. `openapi.json` lists only port 8000.
- `GET /health` returns 503 `DATABASE_UNAVAILABLE` when the database cannot be read.
