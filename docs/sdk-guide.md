# FinTrack Python SDK

`finance_sdk/` is the Python client for the FinTrack API. The assignment requires it to come from the
official [OpenAPI Generator](https://openapi-generator.tech) CLI, so it is generated from
`openapi.json` and never edited by hand.

## Install

Python 3.11 or 3.12. No Java or generator is needed to use it.

```
python -m pip install ./finance_sdk
```

Use a regular install, not `-e`: the outer `finance_sdk/` folder would shadow an editable package when
running from the repository root. After regenerating, run the command again.

pip prints a `BuildBackendWarning` about `install_requires`; it comes from the generated packaging files
and the dependencies are installed correctly (urllib3, python-dateutil, pydantic, typing-extensions).

## Configure

The default server is `http://localhost:8000`. To use another:

```python
from finance_sdk import ApiClient, Configuration
from finance_sdk.api.transactions_api import TransactionsApi

with ApiClient(Configuration(host="http://127.0.0.1:8001")) as client:
    api = TransactionsApi(client)
```

## The five operations

```python
from finance_sdk import TransactionCreateRequest
from finance_sdk.models.reclassify_request import ReclassifyRequest

ride = api.create_transaction(TransactionCreateRequest(
    description="Uber ride", amount="350.25", transaction_type="expense"))   # -> TransactionResponse
api.list_transactions(month="2026-12", transaction_type="expense", category="Transport")  # filters optional
api.get_summary(month="2026-12")                                             # -> MonthlySummaryResponse
api.reclassify_transaction(ride.id, ReclassifyRequest(category="Travel"))    # -> TransactionResponse
api.delete_transaction(ride.id)                                              # -> None (HTTP 204)
```

A month without transactions gives `months == []`. Each method also has a `_with_http_info` form that
returns the status code and headers. A runnable version is `examples/sdk_example.py` (`--host` to
override; it creates two synthetic transactions and deletes only those).

## Money and time

- Amounts and totals are strings with two decimals (`"350.25"`). Pass strings; a float is rejected.
  For arithmetic use `decimal.Decimal`. Expense amounts are positive; `net_balance` may be negative.
- `timestamp` is a timezone-aware UTC `datetime` (or `None` for rows written outside the API). Use
  `.astimezone()` for local display. Months in filters and summaries are UTC months.

## Errors

**Checked by the SDK before sending** (`pydantic.ValidationError`, no HTTP request): amount format
(negative, more than two decimals, not a string), `transaction_type` in a create request, empty
description, transaction id below 1.

**Rejected by the server** (subclass of `finance_sdk.exceptions.ApiException`). `error.status`,
`error.body` (raw JSON) and `error.data` (`code`, `message`, `details`) are available.

| Status | Exception | `error.data.code` |
|---|---|---|
| 404 | `NotFoundException` | `TRANSACTION_NOT_FOUND` |
| 409 | `ConflictException` | `DUPLICATE_TRANSACTION` (`details`: `existing_id`, `window_seconds`) |
| 422 | `UnprocessableEntityException` | `INVALID_AMOUNT` (e.g. `"0.00"`), `INVALID_CATEGORY` (unknown or wrong type), `INVALID_MONTH`, `INVALID_TRANSACTION_TYPE` (list filter), `SEMANTIC_VALIDATION_ERROR` |
| 503 | `ServiceException` | `DATABASE_BUSY`, header `Retry-After` |

```python
from finance_sdk.exceptions import ConflictException

try:
    api.create_transaction(request)
except ConflictException as error:
    print(error.data.details["existing_id"])
```

An unreachable server raises `urllib3.exceptions.MaxRetryError`, not `ApiException`.

urllib3's default retries apply: on `503 DATABASE_BUSY` a `delete_transaction` (and other idempotent
methods) is retried three times, about 3 seconds, before `ServiceException`. `Configuration(retries=False)`
turns this off; `examples/sdk_example.py` does so to avoid unintended resends of financial writes, and the
SDK defaults are left unchanged. A create is not retried on 503.

## Regenerate

Only needed when the API changes.

```
python scripts/export_openapi.py
python -m pip install -r requirements-sdk.txt
python scripts/generate_sdk.py
python -m pip install ./finance_sdk
```

`./generate_sdk.sh` runs the generation step with the project venv; `generate_sdk.bat` is the Windows
equivalent and has not been run on Windows (the drift check itself runs on Ubuntu in CI). `python scripts/generate_sdk.py --check` fails if the
committed SDK differs from a fresh generation (also a CI job).

- Generator: `openapi-generator-cli` 7.29.0 (PyPI, official) with `jdk4py` 25.0.5.1 supplying Java.
- Inputs: `openapi.json`, `openapi-generator-config.yaml`, `openapi-generator-ignore` (leaves out the
  generator's CI files, `git_push.sh` and empty test stubs).
- The script generates into a temporary folder, then replaces `finance_sdk/`, so removed files do not linger.
- Reproducibility: repeated generations on Linux were byte-identical. Other platforms are not verified
  until the CI job passes there; the comparison ignores line endings.

## Limitations

- The generator labels OpenAPI 3.1 support as beta.
- Month, category and list-filter values are only validated by the server.
- `ApiClient` has no `close()`; the context manager is accepted but does not release the connection pool.
- The generated `finance_sdk/README.md` and `docs/` are generator boilerplate; its `git+https` install
  line is a placeholder. Use the install command above.
- The client's amount check accepts a trailing newline; the server rejects it.
