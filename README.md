# FinTrack — Personal Finance Tracker

I built FinTrack to record income and expenses, categorize them automatically and show where the money
goes each month: a FastAPI and SQLite backend, a React dashboard and a Python SDK generated from the API's
OpenAPI schema.

It is a **local, single-user demonstration without authentication**. The API listens on `127.0.0.1` only and
is not meant for hosting real financial data.

## Quick start (Windows)

Needs [Python](https://www.python.org/downloads/) 3.11 or 3.12, [Node.js](https://nodejs.org) 22.12+ or 24,
and Git. No administrator rights, Docker or Java.

**Command Prompt**

```bat
git clone https://github.com/AbhiKesarwani/Personal_Finance_Tracker.git
cd Personal_Finance_Tracker
setupdev.bat
runapplication.bat
```

**PowerShell** (scripts in the current folder need `.\`)

```powershell
git clone https://github.com/AbhiKesarwani/Personal_Finance_Tracker.git
cd Personal_Finance_Tracker
.\setupdev.bat
.\runapplication.bat
```

Then open **http://localhost:5173**. Press Ctrl+C to stop both servers (answer `Y` if Windows asks to
terminate the batch job).

## Quick start (Linux)

Same prerequisites. On Debian or Ubuntu, creating the environment also needs the `python3-venv` package or
[uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/AbhiKesarwani/Personal_Finance_Tracker.git
cd Personal_Finance_Tracker
./setupdev.sh
./runapplication.sh
```

Setup creates `env/`, installs the backend, the SDK and the frontend packages, and prepares the database. It
is safe to run again: existing data is kept.

| URL | |
|---|---|
| http://localhost:5173 | Dashboard |
| http://localhost:8000/docs | Swagger UI (`/redoc`, `/openapi.json` also served) |

## If port 8000 is taken

```bash
./runapplication.sh --backend-port 8001          # Linux
runapplication.bat --backend-port 8001           # Windows
```

The dashboard is pointed at that port automatically (this overrides `frontend/.env.local`); Swagger moves
with it. `--frontend-port N` changes the dashboard port and allows it in CORS. `--check` starts both, runs
read-only checks and exits. The launcher refuses an occupied port and never stops other programs.

## Features

- Add income and expenses; categories are assigned automatically and can be corrected.
- List with month, type and category filters; delete with confirmation.
- Monthly income, expenses, net balance and category totals.
- Expense donut chart, income versus expense bars, near-real-time refresh.
- Duplicate protection, consistent error responses, OpenAPI documentation, generated Python SDK.

![Dashboard](docs/screenshots/desktop.png)

## Stack and architecture

Python, FastAPI, SQLAlchemy, Alembic, SQLite · React, TypeScript, Vite, Axios, TanStack Query, Recharts ·
OpenAPI Generator · pytest, Vitest, Playwright.

![FinTrack architecture: the React dashboard (via Axios) and the generated Python SDK call the FastAPI backend over HTTP; inside it, routes and schemas pass transaction requests to the business-logic services, which use a repository to read and write SQLite. Alembic migrations manage the database schema, and OpenAPI Generator builds the SDK from the exported openapi.json.](docs/images/architecture.png)

| Path | Contents |
|---|---|
| `app/` | API, services, rules, database |
| `alembic/`, `seed_data.sql` | migrations and synthetic sample data |
| `frontend/` | React dashboard |
| `finance_sdk/`, `examples/` | generated SDK and its usage example |
| `scripts/` | setup, launch, seeding, SDK generation, checks |
| `tests/` | backend and SDK tests |
| `docs/` | design notes, verification report and images |
| `spikes/` | experiments behind the database, money and timestamp decisions; not part of the application |

## API

| Method and path | Purpose |
|---|---|
| `POST /transactions/` | add (`description`, `amount`, `transaction_type`) |
| `GET /transactions/` | list; filters `month`, `transaction_type`, `category` |
| `GET /transactions/summary` | monthly totals per category; optional `month` |
| `PATCH /transactions/{id}/reclassify` | correct the category |
| `DELETE /transactions/{id}` | delete |
| `GET /health` | database connectivity |

Errors are `{"code", "message", "details"}` (404, 409, 422, 500, 503). Details: [API contract](docs/api-contract.md).

## Python SDK

Generated with the official OpenAPI Generator CLI and committed, so using it needs no Java. Setup installs it
into `env/`; elsewhere run `python -m pip install ./finance_sdk`.

```python
from finance_sdk import ApiClient, Configuration, TransactionCreateRequest
from finance_sdk.api.transactions_api import TransactionsApi

with ApiClient(Configuration(host="http://localhost:8000", retries=False)) as client:
    api = TransactionsApi(client)
    api.create_transaction(TransactionCreateRequest(
        description="Uber ride", amount="350.25", transaction_type="expense"))
    print(api.get_summary())
```

A full walk-through that cleans up after itself: `python examples/sdk_example.py [--host URL]`.
Regenerating the SDK needs the pinned generator and its bundled Java (`requirements-sdk.txt`); see the
[SDK guide](docs/sdk-guide.md).

## How it behaves

- **Classification** is deterministic keyword rules, not an LLM. Unrecognized text becomes `Other`; reclassify
  to fix mistakes. Expense: Food, Transport, Travel, Rent, Utilities, Shopping, Entertainment, Health,
  Education, Other. Income: Salary, Business & Freelance, Investment, Rental Income, Refund, Other.
- **Duplicates:** the same type, amount and normalized description within 60 seconds is rejected with 409
  (`FINTRACK_DUPLICATE_WINDOW_SECONDS`).
- **Money:** API values are decimal strings. Expenses are stored as negative amounts and shown as positive
  magnitudes. The schema's `REAL` column is summed as integer paise, so totals do not drift.
- **Time:** timestamps and reporting months are UTC.
- **Refresh:** the dashboard refetches after each change and polls every 5 seconds; no WebSockets.

## Database and sample data

The runtime database is `data/finance.db` (not committed). Setup creates it with Alembic and loads 51
synthetic transactions **only when the file is new**; an existing or emptied database is never reseeded.
`data/sample_finance.db` is a committed copy of the sample. Optional settings are listed in
[.env.example](.env.example).

## Tests

```bash
./run_tests.sh         # Windows: run_tests.bat — backend, SDK and frontend tests
```

| From | Command |
|---|---|
| root, in `env` | `python -m pytest` |
| `frontend/` | `npm test`, `npm run typecheck`, `npm run build` |
| `frontend/` | `npm run e2e` (real browser; see [frontend guide](docs/frontend-guide.md)) |
| root, in `env` | `python scripts/export_openapi.py --check`, `python scripts/generate_sdk.py --check` |

GitHub Actions runs the tests on Ubuntu and Windows and exercises the setup and launch scripts on both.
`setupdev.bat` and `runapplication.bat` have passed on a native Windows runner; stopping with Ctrl+C on a
Windows desktop, `run_tests.bat` and `generate_sdk.bat` have not been exercised.

## Known limitations

- No authentication, multiple users or currencies; amounts are INR.
- Keyword rules cover English only and can misread context.
- The transaction list is not paginated; automated browser testing covers Chromium only.
- SQLite allows one writer at a time; a busy database returns 503.

## Documentation

[Architecture](docs/architecture.md) · [Decisions](docs/decisions.md) · [API](docs/api-contract.md) ·
[SDK](docs/sdk-guide.md) · [Frontend](docs/frontend-guide.md) ·
[Verification](docs/verification-report.md)
