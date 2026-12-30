# Phase 05 report: official Python SDK

## A. Status
**COMPLETE on Linux. Native Windows NOT VERIFIED.** No API, business-rule, schema or `openapi.json` change.

## B. Generator
`openapi-generator-cli` 7.29.0, official PyPI package, with `jdk4py` 25.0.5.1 (Java 25) from `requirements-sdk.txt`.
Executable `env/bin/openapi-generator-cli`. No system Java; consumers need neither.

```
python scripts/generate_sdk.py [--check]
# runs: openapi-generator-cli generate -i openapi.json -g python -o <temp dir> -c openapi-generator-config.yaml
```

The script first copies `openapi-generator-ignore` to `<temp dir>/.openapi-generator-ignore`. The
`--ignore-file-override` option was tried first and did not exclude the files, including `git_push.sh`.

## C. Package
`finance_sdk/` (40 committed files): `pyproject.toml`, `setup.py`, generator metadata, `docs/`, and
`finance_sdk/` with `api/{transactions,health}_api.py`, `models/`, `configuration.py`, `exceptions.py`.
Version 1.0.0. No generated source was edited.

## D. Methods (`TransactionsApi`)
| Signature | Returns |
|---|---|
| `create_transaction(transaction_create_request)` | `TransactionResponse` |
| `list_transactions(month=None, transaction_type=None, category=None)` | `List[TransactionResponse]` |
| `get_summary(month=None)` | `MonthlySummaryResponse` |
| `reclassify_transaction(transaction_id, reclassify_request)` | `TransactionResponse` |
| `delete_transaction(transaction_id)` | `None` |

## E. Install and import
`python -m pip install ./finance_sdk`, verified in the project venv (3.12.3) and in new venvs on 3.11.15 and
3.12.3: imports work from the repository root and an unrelated directory and resolve to `site-packages`;
`pip check` clean; default host `http://localhost:8000`. Dependencies: urllib3, python-dateutil, pydantic,
typing-extensions. The Phase 01 spike package that was installed in the venv was removed first; a test now
fails if the installed SDK differs from the committed source.

## F. Live evidence (`tests/sdk/`, production app, real HTTP, temporary migrated database, random port)
| Operation | Observed |
|---|---|
| create | 201; `"350.25"`, Transport, `auto_tagged` true, UTC timestamp; stored as -350.25; income `"50000.00"` Salary |
| list | unfiltered, month, type, category, combined, empty |
| summary | all and one month; income 50000.00, expenses 350.25, net 49649.75, category totals |
| reclassify | Transport to Travel; `auto_tagged` false; amount, description, timestamp unchanged; summary updated |
| delete | 204, empty body, returns `None`; gone from list and summary |

## G. Money and errors
`0.01`, `12.50`, `999999999.99` round-trip unchanged; totals match `Decimal` and integer paise.
Server rejections raise typed exceptions with status, raw `body` and parsed `data`: 404, 409 (with
`details`), 422 (amount, category, month, type, semantic), 503 busy (`Retry-After`). Client-side checks raise
`pydantic.ValidationError` without sending. Full table: `sdk-guide.md`.

Found: on 503, urllib3 retries `delete_transaction` three times (measured 3.4 s; 0.1 s with `retries=False`)
before `ServiceException`. Documented, not changed.

## H. Example
`examples/sdk_example.py` run twice by a test against a live server: exit 0, two created and two deleted each
time, a pre-existing transaction untouched. With no server it exits 1 with a message.

## I. Tests
| Command | Result |
|---|---|
| `python -m pytest` (3.12 venv) | 435 passed, 1 warning (423 earlier + 12 SDK) |
| `python -m pytest` (new 3.11 venv, CI install steps) | 435 passed, 1 warning |
| `python -m pytest spikes` | 111 passed (Phase 01 experiments and their generated stubs) |
| `python scripts/export_openapi.py --check` | current |
| `python scripts/smoke_test.py --port 8001` | passed |
| `python scripts/generate_sdk.py --check` (project venv and new venv) | matches, 40 files |

The warning is Starlette's `TestClient` deprecation notice. Phase 01 `live_checks.py` was not rerun; it tests
the spike application, and `tests/sdk/` covers the production one. Sample database hash unchanged.

## J. Gates
| Gate | Linux | Windows |
|---|---|---|
| SDK01 spec current | PASS | NOT VERIFIED |
| SDK02 generator pinned | PASS | NOT VERIFIED |
| SDK03 generated | PASS | NOT VERIFIED |
| SDK04 regular install | PASS | NOT VERIFIED |
| SDK05 imports | PASS | NOT VERIFIED |
| SDK06 default host | PASS | NOT VERIFIED |
| SDK07 other host | PASS | NOT VERIFIED |
| SDK08-12 five operations | PASS | NOT VERIFIED |
| SDK13 money | PASS | NOT VERIFIED |
| SDK14 errors | PASS | NOT VERIFIED |
| SDK15 example | PASS | NOT VERIFIED |
| SDK16 regeneration | PASS (byte-identical on repeat) | NOT VERIFIED |
| SDK17 regression | PASS | NOT VERIFIED |
| SDK18 SDK tests in CI | configured; NOT VERIFIED on GitHub | NOT VERIFIED |
| SDK19 local checkpoint | PASS (the commit containing this report) | n/a |
| SDK20 no push or scope expansion | PASS | n/a |

## K. CI
Matrix unchanged. Added: `pip install ./finance_sdk`, an import check outside the repository (SDK tests run
in `pytest`), and an `sdk-drift` job on Ubuntu. The YAML parses; none of this has run on GitHub. The run for
the Phase 04 commit 056ff6f was still queued when checked, so there is no Windows evidence at all yet. The
earlier run for 89c3767, whose workflow file was empty, is recorded as failed.

## L. Limitations and risks
- `generate_sdk.bat` and `.sh` wrap the Python script; the `.bat` has not been run.
- Generated README and packaging contain placeholders and boilerplate; pip warns that `install_requires` is overwritten.
- `ApiClient` has no `close()`.
- The drift job depends on PyPI still serving the two pinned packages.

## M. Git and Phase 06
Local commit on `main`, one ahead of `origin/main`; nothing pushed. Ready for Phase 06 (frontend) on approval.

## N. Owner actions
1. Review, then `git push origin main`.
2. Check the Actions run: all four `backend` jobs and `sdk-drift`.
