# FinTrack API

Base URL `http://localhost:8000`. Swagger UI `/docs`, ReDoc `/redoc`, schema `/openapi.json` (committed copy: `openapi.json`).

## Start

```
python scripts/seed_database.py --runtime   # first: creates and seeds a new database
python main.py                              # 127.0.0.1:8000
python main.py --port 8001                  # or FINTRACK_PORT=8001
```

Run the seed script before any `alembic upgrade head`, or a new database gets no sample data. Startup refuses a missing or out-of-date database. After changing routes or models run `python scripts/export_openapi.py`.

## Endpoints

| Method and path | operationId | Success | Errors |
|---|---|---|---|
| `POST /transactions/` | `create_transaction` | 201 | 409, 422, 500, 503 |
| `GET /transactions/` | `list_transactions` | 200 | 422, 500, 503 |
| `GET /transactions/summary` | `get_summary` | 200 | 422, 500, 503 |
| `PATCH /transactions/{transaction_id}/reclassify` | `reclassify_transaction` | 200 | 404, 422, 500, 503 |
| `DELETE /transactions/{transaction_id}` | `delete_transaction` | 204, empty | 404, 422, 500, 503 |
| `GET /health` | `health_check` | 200 | 500, 503 |

List filters: `month` (`YYYY-MM`), `transaction_type` (`income`, `expense`), `category`. Summary filter: `month`. Unknown query parameters are ignored; unknown body fields are rejected.

## Examples

```
POST /transactions/  {"description": "Uber ride", "amount": "350.25", "transaction_type": "expense"}
201 {"id": 1, "description": "Uber ride", "amount": "350.25", "transaction_type": "expense",
     "category": "Transport", "auto_tagged": true, "timestamp": "2026-12-30T16:33:36Z"}

PATCH /transactions/1/reclassify  {"category": "Travel"}
200 the same object with "category": "Travel", "auto_tagged": false

GET /transactions/summary?month=2026-12
200 {"months": [{"month": "2026-12", "total_income": "50000.00", "total_expenses": "350.25",
     "net_balance": "49649.75", "categories": [{"category": "Transport",
     "transaction_type": "expense", "total": "350.25", "count": 1}]}]}
```

(The last example is abbreviated to one category.)

## Values

- Amounts are INR. Send a decimal string such as `"350.25"`: positive, at most `999999999.99`, two decimals. JSON numbers are accepted, but the JSON parser can drop excess digits (`1.0000000000000000001` is stored as `1.00`).
- Responses use two-decimal strings; expenses are positive; `net_balance` is signed.
- Timestamps and reporting months are UTC. A transaction between 00:00 and 05:30 IST on the 1st counts in the previous month.
- Descriptions are trimmed, 1 to 255 characters.
- Categories: expense Food, Transport, Travel, Rent, Utilities, Shopping, Entertainment, Health, Education, Other; income Salary, Business & Freelance, Investment, Rental Income, Refund, Other.
- Duplicate: same direction, amount and normalized description within 60 seconds.

## Errors

`{"code": "...", "message": "...", "details": {}}`

| Status | Codes |
|---|---|
| 422 | `INVALID_INPUT`, `INVALID_AMOUNT`, `INVALID_DESCRIPTION`, `INVALID_TRANSACTION_TYPE`, `INVALID_CATEGORY`, `INVALID_MONTH`, `SEMANTIC_VALIDATION_ERROR` |
| 404 | `TRANSACTION_NOT_FOUND`, `NOT_FOUND` (unknown route) |
| 405 | `METHOD_NOT_ALLOWED` |
| 409 | `DUPLICATE_TRANSACTION` (`details`: `existing_id`, `window_seconds`) |
| 503 | `DATABASE_BUSY` (with `Retry-After`), `DATABASE_UNAVAILABLE` (health only) |
| 500 | `INTERNAL_ERROR` |

Request-validation errors list `details.errors[{field, message}]`, at most 20; input values are never echoed.

## CORS

Allowed: `http://localhost:5173`, `http://127.0.0.1:5173` and the API's own loopback origins. Override the frontend list with `FINTRACK_CORS_ORIGINS` (comma-separated, no `*`). No credentials.

## Known classification limits

Keyword rules, English only: "coffee table" is Food; "Rent paid, refund pending" is accepted as income; unrecognized text is Other. Reclassification corrects a category but cannot override a semantic rejection.
