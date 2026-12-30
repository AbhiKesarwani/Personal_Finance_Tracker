# Phase 04 Report: FastAPI REST API

Date: 30 December 2026. Deadline: 1 January 2027.

## A. Status

**COMPLETE.** API01 to API20 pass on Linux. Phase 05 has not been started. Schema and sample database are unchanged.

## B. Files

| File | Change |
|---|---|
| `main.py`, `app/main.py` | launcher and application factory |
| `app/api/` | routes, health, errors, dependencies |
| `app/schemas/` | request, response and error models |
| `app/db/readiness.py` | startup check |
| `app/db/session.py`, `app/core/config.py` | shared session scope; CORS origins setting |
| `app/services/semantics.py`, `transactions.py` | rent-share correction; window in duplicate details |
| `scripts/export_openapi.py`, `openapi.json` | schema export |
| `scripts/smoke_test.py` | live smoke test |
| `tests/api_support.py`, `tests/integration/test_api_*.py` | HTTP tests |
| `requirements.txt`, `.env.example` | uvicorn 0.58.0; CORS variable |
| `docs/` | contract, architecture, decisions, this report |

## C, D. Endpoints and examples

See `api-contract.md`. Actual responses are in section H.

## E. Errors and non-finite input

24 hostile bodies, each sent to create and reclassify, return 422 in the standard shape with a response under 4 KB: `NaN`, `Infinity`, `-Infinity`, `1e400`, booleans, non-finite strings, 401 and 5,001 digit values, lone surrogates (also in field names), a 100,000-character key, 5,000 unknown keys, broken or empty JSON, non-UTF-8 and deeply nested input. Input values are not echoed.

Also tested: 503 with `Retry-After` for create, reclassify and delete under a held write lock; 500 is sanitized, keeps CORS headers, and logs the exception type and code location without the message; a dropped table gives 500, not 503.

## F. HTTP concurrency

Real uvicorn over loopback sockets, temporary database:

| Run | Requests | 201 | 409 | Other | Rows |
|---|---|---|---|---|---|
| 1 | 20 | 1 | 19 | 0 | 1 |
| 2 | 20 | 1 | 19 | 0 | 1 |
| 3 | 20 | 1 | 19 | 0 | 1 |
| 4 | 20 | 1 | 19 | 0 | 1 |
| 5 | 20 | 1 | 19 | 0 | 1 |

## G. OpenAPI and SDK readiness

`openapi.json` passes `openapi-generator-cli validate` with no issues and a test fails if it drifts from the application. A throwaway generation (7.29.0, outside the project) succeeded: `TransactionsApi` has the five operations, `amount` is a string with a client-side pattern check, no wrapper models, default host `http://localhost:8000`. Warnings: the two seen in Phase 01. It also produced a `HealthApi`. The final SDK is Phase 05.

## H. Live smoke test

`python scripts/smoke_test.py --port 8001`, temporary database:

| Request | Result |
|---|---|
| `GET /health` | 200 `{"status": "ok"}` |
| create expense 350.25 | 201, `Transport`, `auto_tagged: true` |
| same again | 409, `existing_id: 1`, `window_seconds: 60` |
| create income 50000 | 201, `Salary`, `"50000.00"` |
| list | 200, two rows, newest first |
| summary | 200, net `49649.75` |
| reclassify to Travel | 200, `auto_tagged: false` |
| summary | 200, category `Travel` |
| delete | 204, empty |
| list, summary | one row; expenses `0.00` |
| `/openapi.json`, `/docs` | 200; servers 8001 then 8000 |

The server it started was stopped. With port 8000 occupied, `python main.py` exits with "address already in use".

## I. Tests

| Command | Result |
|---|---|
| `env/bin/python -m pytest` | 423 passed (307 earlier, 116 new), three consecutive runs |
| same, fresh Python 3.11.15 environment | 423 passed |
| `pytest spikes --ignore=spikes/sdk/generated` | 99 passed |
| `spikes/concurrency/experiment.py` | 33/33 protected runs |
| `scripts/export_openapi.py --check` | current |
| `alembic check` on the sample database | no drift |

One warning: Starlette's test client prefers `httpx2`. Coverage was not measured. Phase 01 live SDK checks (spike code only) were not rerun.

Defects found and fixed during this phase:

1. The error middleware also caught startup failures, hiding a database refusal (4 tests failed).
2. Swagger UI opened at `127.0.0.1` would have been blocked by CORS when calling `localhost`. Found by review.

## J. Acceptance gates

| Gate | Result | Gate | Result |
|---|---|---|---|
| API01 start | PASS | API11 non-finite input | PASS |
| API02 lifespan, readiness | PASS | API12 HTTP concurrency | PASS |
| API03 sessions | PASS | API13 Swagger, schema | PASS (pages served; not clicked through in a browser) |
| API04 create | PASS | API14 SDK readiness | PASS |
| API05 list | PASS | API15 CORS | PASS |
| API06 summary | PASS | API16 semantic correction | PASS |
| API07 reclassify | PASS | API17 smoke test | PASS |
| API08 delete | PASS | API18 regression | PASS |
| API09 health | PASS | API19 schema, sample | PASS |
| API10 errors | PASS | API20 scope | PASS |

## K. Limitations

- No authentication; the server listens on 127.0.0.1 only and `main.py` offers no other host.
- Unknown query parameters are ignored, so a misspelled filter returns everything.
- No pagination, as approved.
- `/docs` and `/redoc` load their scripts from a CDN and need internet access.
- `timestamp` is nullable in the schema only for rows written outside the API.
- Keyword classification limits are in `api-contract.md`.

## L. Git and Phase 05 readiness

Branch `main`, local commit `feat: expose validated financial services through FastAPI`; nothing pushed. Placeholder files for later phases remain untracked.

Phase 05 can generate the SDK from `openapi.json`. Still to build: SDK, React frontend, setup and run scripts, README.

## M. Windows and port 8000

- Nothing has run on Windows. File locking, WAL, `main.py` and the future `.bat` files need a Windows machine or CI runner. The hard link used by the seed script have a fallback, untested there.
- Port 8000 is held by another project's container, left untouched. To use the default port, stop it yourself; otherwise the SDK's default URL reaches that application.
