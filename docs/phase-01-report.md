# Phase 01 Report: Environment Setup and Technical Validation

Date: 30 December 2026. Deadline: 1 January 2027.

## A. Executive summary

**Status: COMPLETE.** All 12 gates pass on Linux. Phase 02 has not been started.

Major findings:

1. SQLAlchemy's defaults are unsafe here: a synchronized race inserted 20 of 20 duplicates, and the default `DateTime` type lost a month-boundary row. Both fixes are validated.
2. Default FastAPI returns 500 for a `NaN` body. Fixed by a custom validation handler.
3. The approved database constraints accept `Infinity` (amendment AM-01).
4. The workspace already contained a scaffold of **empty (0-byte) files** for the full application. It was left as is, except the four files Phase 01 required.

Critical risks:

- **Port 8000 is used by a Docker container belonging to another project.** Until it is stopped, FinTrack cannot start there and the SDK's default URL reaches the other application. It was not touched.
- **Windows is untested**, and the Windows scripts are explicit deliverables.
- **Time:** two days remain.

Recommendation: approve Phase 02 after deciding the items in section J.

## B. Environment

| Item | Value |
|---|---|
| Directory | `~/Documents/Assignment_Coding_Challenge` |
| OS | Linux Mint 22.3, kernel 7.0.0-44-generic |
| Python (project) | 3.12.3, `env/bin/python` from `/usr/bin/python3.12` |
| Other Python | 3.11.15, `~/.local/bin/python3.11`; no 3.13 on the host |
| pip / uv | 26.3.1 in `env` (system 24.0) / 0.11.24 |
| Node / npm | 24.18.0 (`~/.nvm`) / 11.16.0 |
| Java | None on system; 25.0.5 inside `env` via `jdk4py` |
| Git | 2.43.0 |
| SQLite | 3.45.1 (3.12), 3.53.1 (3.11) |
| OpenAPI Generator CLI | none found beforehand; 7.29.0 installed in `env` |
| Disk | 9.2 GB free at audit; `env` 205 MB |

Pinned packages: `spikes/requirements-phase01.txt`. Key ones: fastapi 0.170.3, starlette 1.11.2, pydantic 2.14.4, SQLAlchemy 2.1.10, uvicorn 0.58.0, httpx 0.29.0, pytest 9.2.0.

Compatibility findings:

- `python3 -m venv` fails (no `ensurepip`; `python3.12-venv` not installed). `env/` was made with `uv venv env --python /usr/bin/python3.12 --seed`.
- Python 3.13 was not used or tested.
- Alembic 1.20.1 was resolved with a dry run only; not installed or exercised.
- Frontend probe in a throwaway folder: react 19.3.1, vite 8.4.6, typescript 7.1.2, axios 1.23.0, @tanstack/react-query 5.109.0, recharts 3.11.3 installed, type-checked and built on Node 24. Linting tools with TypeScript 7 were not checked.
- Starlette's `TestClient` warns that `httpx` is deprecated in favour of `httpx2`.
- Documents: assignment PDF read; **architecture review PDF not present**.

Setup commands:

```
git init -b main
uv venv env --python /usr/bin/python3.12 --seed
uv pip install --python env/bin/python fastapi uvicorn pydantic "SQLAlchemy>=2,<3" pytest httpx "openapi-generator-cli[jdk4py]"
```

## C. Files created or modified

| File | Purpose |
|---|---|
| `.gitignore`, `.gitattributes` | filled (were empty) |
| `docs/architecture.md`, `docs/decisions.md` | filled (were empty) |
| `docs/phase-01-report.md` | this report |
| `spikes/common.py`, `conftest.py` | experimental engine, types, duplicate logic |
| `spikes/concurrency/` | SP-02 experiment and tests, SP-07 tests |
| `spikes/money/` | SP-03 module and tests |
| `spikes/timestamps/` | SP-04 tests |
| `spikes/sdk/` | SP-05/06 app, config, generate and live-check scripts, controls |
| `spikes/run_all.sh` | reproduces everything |
| `spikes/requirements-phase01.txt` | pinned versions |
| `spikes/evidence/` | logs from the last run (home paths replaced) |

## D. Experiments

Reproduce all: `spikes/run_all.sh`. Last run: 33/33 protected concurrency runs, 99/99 tests, 33/33 live SDK checks. The 99 tests and the concurrency experiment also pass on Python 3.11.15.

| Spike | Objective and approach | Command | Expected / observed | Remaining limits |
|---|---|---|---|---|
| SP-02 | Race safety; 20 threads or processes behind a barrier | `env/bin/python spikes/concurrency/experiment.py`, `pytest spikes/concurrency` | 1 insert, 19 rejections / as expected | Linux only |
| SP-03 | Precision; pure module, SQLite round-trips | `pytest spikes/money` | paise equals Decimal / as expected | JSON float precision |
| SP-04 | Storage format and boundaries; fixed timestamps | `pytest spikes/timestamps` | default type mismatches, custom type does not / as expected | whole seconds |
| SP-05/06 | Generate, install, call live server | `spikes/sdk/generate.sh`, `spikes/sdk/run_live.sh` | clean models, port 8000 / as expected after one fix | isolated network; Swagger not viewed in a browser |
| SP-07 | Lock timeout | `pytest spikes/concurrency/test_busy_spike.py` | identifiable, recoverable / as expected | busy at commit not exercised |

Failures and fixes:

1. First concurrency run hung: 20 threads each held a connection at a barrier, but the pool allows 15. Forced races now use a pool of 20, barriers have timeouts. The protected runs use the default pool.
2. Request `amount` was missing its `pattern` in the schema (`Field` placed after `BeforeValidator`). Live tests passed anyway; found by reading the schema. Reordered, assertions added, SDK regenerated.
3. An early test count of 111 included 12 generator placeholder tests; they are now excluded.

## E. Concurrency evidence

Every protected run, from `spikes/evidence/concurrency.log` (B) and `sdk-live.log` (HTTP):

| Series | Runs | Requests each | Inserted | Duplicate | Other errors | Final rows |
|---|---|---|---|---|---|---|
| B1 threads | 25 (every run) | 20 | 1 | 19 | 0 | 1 |
| B2 threads, 20 ms pause after lookup | 5 (every run) | 20 | 1 | 19 | 0 | 1 |
| B3 separate OS processes | 3 (every run) | 20 | 1 | 19 | 0 | 1 |
| HTTP POSTs to live uvicorn | 5 (every run) | 20 | 1 (201) | 19 (409) | 0 | 1 |

Unprotected:

| Variant | Result |
|---|---|
| A1 natural race, separate transactions, 30 runs | every run duplicated: 8 to 15 rows |
| A2 deliberately synchronized, separate transactions | 20 inserted |
| A3 deliberately synchronized, one Session, default SQLAlchemy | 20 inserted |
| A4 deliberately synchronized, explicit `BEGIN DEFERRED` | 1 inserted, 19 immediate busy errors (timeout not honoured) |

A1 counts vary between runs.

Also verified: capitalization, spacing, full-width characters, curly apostrophes and `12.5`/`12.50` are duplicates; different amount, description, direction or punctuation are not; ages 0 and 59 s are duplicates; 60, 61 and future-dated are not. Reads issue only `BEGIN DEFERRED`, are not blocked by a writer, and do not block a writer's commit.

## F. Monetary evidence

- Valid: `"12.50"`, `"12.5"`, `12.5`, `100`, `"100"`, `"0.01"`, `0.01`, `"999999999.99"`, `999999999.99`.
- Invalid: zero forms, negatives, `12.345`, `"1e2"`, padded and newline-suffixed strings, booleans, null, lists, empty, `"007"`, `"+5"`, `".5"`, `"5."`, `"1,000"`, non-ASCII digits, NaN, infinities, over-maximum, very large numbers.
- 2,000,002 signed values (edges and random) round-tripped through double and SQLite: 0 mismatches.
- Dataset of 20,000 rows, 21 month/category/type groups: integer paise and SQL aggregation match the Decimal reference exactly; naive float addition differed in all 21 groups. `SUM(amount)` gave `-10167008819.369999` against `-10167008819.37`.
- `CAST(0.29 * 100 AS INTEGER)` is 28; `ROUND` is required.
- `SUM` of integers raises `integer overflow`; needs at least 92,233,721 maximum-value rows. Handling: catch that error and sum in Python (tested).
- Constraints reject wrong signs, zero, text, blobs, NaN, infinities (with AM-01) and unknown types. Numeric text such as `'12.5'` is converted to REAL and accepted.

## G. Timestamp evidence

- `CURRENT_TIMESTAMP` gives `YYYY-MM-DD HH:MM:SS`; default SQLAlchemy `DateTime` adds `.000000`. With both present, `ts >= 2026-12-01` found 1 of 2 boundary rows.
- With the custom type, raw and ORM rows at all four boundaries filter correctly into November, December and January, and are stored identically.
- `+05:30` values convert to UTC; naive values are rejected; output is `2026-12-31T23:59:59Z`.
- `9999-12` overflows `datetime` and must be rejected.
- Duplicate-window boundaries are tested with an injected clock (section E).

## H. SDK evidence

Generator 7.29.0. Command (from `spikes/sdk/generate.sh`):

```
env/bin/openapi-generator-cli generate -i spikes/sdk/openapi.json -g python \
  -o spikes/sdk/generated -c spikes/sdk/generator-config.yaml
```

Config: `packageName: finance_sdk`, `projectName: finance-sdk`, `packageVersion: 0.0.1`, `hideGenerationTimestamp: true`. Schema validation: no issues. Install: `uv pip install --python env/bin/python ./spikes/sdk/generated`.

```
finance_sdk/  api/transactions_api.py  api_client.py  configuration.py  rest.py  exceptions.py
              models/{category_total, error_response, month_summary, monthly_summary_response,
                      reclassify_request, transaction_create_request, transaction_record}.py
```

- `from finance_sdk import ApiClient` and `from finance_sdk.api.transactions_api import TransactionsApi` work; default host `http://localhost:8000`.
- `amount` is `StrictStr` in the models; no wrapper.
- The live server ran on real `localhost:8000` inside a private network namespace (`unshare -rn`), because the host port is occupied. The port was checked first and the server stopped afterwards.
- The five mandatory operation IDs are present. Summary is a fixed stub and the month filter is not implemented: these probe the schema only.

```
POST /transactions/ {"description":"Lunch","amount":"12.50","transaction_type":"expense"}
201 {"id":1,"description":"Lunch","amount":"12.50","transaction_type":"expense",
     "category":"Other","auto_tagged":true,"timestamp":"2026-12-29T18:29:34Z"}
409 {"code":"DUPLICATE_TRANSACTION","message":"A matching transaction was just created","details":{}}
```

Errors: typed 404, 409 and 422 in the SDK; 204 returns `None`; JSON numbers 40 and 12.5 accepted by direct HTTP; 23 malformed bodies all returned 422 in the standard shape; a held lock returned 503 with `Retry-After: 1` after the 500 ms test timeout; no traceback in the server log.

Warnings: "OpenAPI 3.1 support is still in beta" and "Failed to get the schema name: null". No defect seen in the output.

Controls: `str | float` produces `amount.py` wrapper; default FastAPI gives 500 on `NaN`; no `servers` gives `http://localhost`.

Packaging hazard: with an **editable** install, a root folder named `finance_sdk/` shadows the package and `from finance_sdk import ApiClient` fails. A regular install works. The repository has such a folder.

## I. Acceptance gates

| Gate | Result | Evidence |
|---|---|---|
| G01 compatibility | PASS | section B (Alembic resolution only) |
| G02 virtual environment | PASS | all runs used `env/` |
| G03 concurrency | PASS | section E |
| G04 money | PASS | section F |
| G05 timestamps | PASS | section G |
| G06 SDK generation | PASS | section H |
| G07 SDK to live server | PASS | `sdk-live.log` |
| G08 default server | PASS | `http://localhost:8000`; host port conflict noted |
| G09 money strings | PASS | `sdk-live.log` |
| G10 lock timeout | PASS | SP-07 and HTTP 503 |
| G11 documentation | PASS | `docs/` |
| G12 no production code | PASS | code only under `spikes/`; app files still empty |

## J. Decisions needed

Amendment:

- **AM-01** add `CHECK (abs(amount) <= 999999999.99)`. Recommended.

Contract points to confirm (recommendation in each):

1. JSON numeric amounts can lose excess digits before validation (`1.0000000000000000001` becomes `1.00`), against "do not silently round". Recommend documenting it as a limit of the compatibility path.
2. Response amounts are absolute, as the PDF says "displayed as absolute values". Recommend keeping.
3. The PDF says `type`; the design uses `transaction_type`. Recommend keeping `transaction_type`.
4. Generator from PyPI with bundled Java instead of global npm. Recommend PyPI.
5. Spike choices: blank descriptions and unknown request fields are rejected; `"007"`, `"+5"`, `".5"` are not canonical. Description has no maximum length; decide whether to add one.
6. Reclassify and the category filter accept any string in the spike. Recommend validating against the category list for the transaction's type.

## K. Git and workspace

- Branch `main`, no commits, nothing pushed, no remote.
- Everything is untracked, including the empty scaffold and the 3.9 MB assignment PDF. Decide whether the PDF belongs in a public repository before the first commit.
- Retained (ignored): `env/` with the spike `finance_sdk` 0.0.1 installed (reinstall in Phase 02), `spikes/sdk/generated/`, `openapi.json`, `generate.log`.
- Cleaned: temporary databases, Python caches, SDK build folders.
- No server process from this work is running. Your Docker containers were left alone.

## L. Phase 02 readiness

Ready: environment, engine and transaction setup, timestamp type, money rules, error handling, SDK pipeline.

Open:

- Decisions in section J.
- Port 8000 must be free to run the app on this machine.
- `setupdev.sh` using `python3 -m venv` will fail here without `python3.12-venv` (needs your approval to install), or it can fall back to `uv`.
- Windows scripts need a Windows machine or a GitHub Actions runner; a runner requires a GitHub repository, which needs your authorization.
- Classification rules are recorded but not implemented.
