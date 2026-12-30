# Phase 03 Report: Core Business Logic

Date: 30 December 2026. Deadline: 1 January 2027.

## A. Status

**COMPLETE.** BL01 to BL17 pass on Linux. Phase 04 has not been started. Schema, migration and sample database are unchanged.

## B. Files

| File | Content |
|---|---|
| `app/core/money.py`, `validation.py`, `categories.py`, `errors.py` | rules and exceptions |
| `app/services/classification.py`, `semantics.py`, `text.py`, `duplicates.py` | classification, semantic check, normalization |
| `app/services/transactions.py`, `summary.py`, `results.py` | use cases and result values |
| `app/repositories/transactions.py` | queries |
| `tests/unit/test_money.py`, `test_validation.py`, `test_classification.py` | unit tests |
| `tests/integration/test_service_*.py`, `test_summary.py` | service tests |
| `docs/` | V2.2 and this report |

No new dependencies.

## C. Business rules

See section 18 of `architecture.md`. Two choices to note:

- The semantic list omits "tuition fee" and "loan repayment": a tutor's fee or a friend's repayment is genuine income. An earlier draft rejected them.
- "tenant" counts as a sign of rental income.

## D. Classification (actual outputs)

| Input | Type | Result |
|---|---|---|
| Uber | expense | Transport |
| Uber Eats | expense | Food |
| McDonald’s | expense | Food |
| Monthly rent | expense | Rent |
| Electricity bill | expense | Utilities |
| Flight ticket | expense | Travel |
| Train ticket for vacation | expense | Travel |
| Netflix subscription | expense | Entertainment |
| Pharmacy purchase | expense | Health |
| University tuition | expense | Education |
| Amazon purchase | expense | Shopping |
| Salary to cook | expense | Other |
| Unknown thing | expense | Other |
| Monthly salary | income | Salary |
| Freelance payment | income | Business & Freelance |
| Uber driver payout | income | Business & Freelance |
| Rental income | income | Rental Income |
| Dividend received | income | Investment |
| Amazon refund | income | Refund |
| Unknown thing | income | Other |
| Rent | income | SEMANTIC_VALIDATION_ERROR |
| Monthly rent payment | income | SEMANTIC_VALIDATION_ERROR |

Every `auto_tagged` row in the seed data gets the same category from the classifier.

## E. Monetary validation

48 tests pass: valid strings and numbers, both limits, noncanonical strings, excess precision, non-finite values, booleans, huge values, storage round-trip on 100,004 signed values, and parity with `Decimal`. Error details never echo the input. JSON numbers keep the known parser precision limit. Halves in raw sub-paisa rows are rounded as SQLite rounds them, so lists and summaries agree.

## F. Production concurrency

20 threads, independent sessions, real `TransactionService`, temporary file database:

| Run | Requests | Inserted | Duplicate | Other errors | Rows |
|---|---|---|---|---|---|
| 1 | 20 | 1 | 19 | 0 | 1 |
| 2 | 20 | 1 | 19 | 0 | 1 |
| 3 | 20 | 1 | 19 | 0 | 1 |
| 4 | 20 | 1 | 19 | 0 | 1 |
| 5 | 20 | 1 | 19 | 0 | 1 |
| 6 | 20 | 1 | 19 | 0 | 1 |
| 7 | 20 | 1 | 19 | 0 | 1 |

## G. Monthly summary

December 2026 from the sample data: income `139039.60`, expenses `37618.75`, net `101420.85`; first category `{"category": "Education", "transaction_type": "expense", "total": "2680.00", "count": 2}`.

1,500 random rows over three months match a `Decimal` reference for every group and total. 1,000 maximum amounts total exactly `999999999990.00`. The overflow fallback was exercised with a real SQLite overflow on an unconstrained test table. The sample database gives the Phase 02 monthly figures.

## H. Reclassification and deletion

On a copy of the sample data, November 2026:

| Step | Expenses | Net | Shopping | Education |
|---|---|---|---|---|
| before | 134667.60 | -31368.60 | 74990.00 | 18000.00 |
| reclassify #20 to Education (`auto_tagged=false`) | 134667.60 | -31368.60 | - | 92990.00 |
| delete #20 | 59677.60 | 43621.40 | - | 18000.00 |

Tests also cover: other fields unchanged, same-category confirmation, wrong-direction category rejected, missing ids, and unrelated rows kept.

## I. Tests

| Command | Result |
|---|---|
| `env/bin/python -m pytest` | 307 passed (92 from Phase 02, 215 new) |
| same, Python 3.11.15 fresh environment | 307 passed |
| `env/bin/python -m pytest spikes --ignore=spikes/sdk/generated` | 99 passed |
| `env/bin/python spikes/concurrency/experiment.py` | 33/33 protected runs |
| `env/bin/alembic -x db=data/sample_finance.db check` (absolute path) | no drift |

Coverage was not measured. The Phase 01 live SDK checks were not rerun: they use only spike code. One warning: Starlette's test client prefers `httpx2`.

Deliberately breaking the code in a temporary copy was detected each time: no `BEGIN IMMEDIATE` (8 failures), inclusive 60 s boundary (2), `match` instead of `fullmatch` (5), no rollback (4).

A few full runs took about 45 s instead of 16 s; all passed. It did not recur in 12 timed runs. The likely cause is two tests that committed thousands of rows one at a time (not proven); they now use one commit each.

## J. Acceptance gates

| Gate | Result | Evidence |
|---|---|---|
| BL01 money validation | PASS | E |
| BL02 Decimal parity | PASS | E, G |
| BL03 category registry | PASS | registry tests |
| BL04 classification | PASS | D |
| BL05 semantic validation | PASS | D, tests |
| BL06 normalization | PASS | tests |
| BL07 atomic duplicate detection | PASS | F, lock-before-clock test |
| BL08 concurrency | PASS | F |
| BL09 creation | PASS | service tests |
| BL10 listing and filters | PASS | service tests |
| BL11 reclassification | PASS | H |
| BL12 deletion | PASS | H |
| BL13 summaries | PASS | G |
| BL14 busy handling | PASS | create, reclassify, delete, commit and read cases |
| BL15 tests | PASS | I |
| BL16 documentation | PASS | V2.2 |
| BL17 scope | PASS | no routes, HTTP handlers, SDK, frontend or scripts |

## K. Limitations

- Keyword rules misread some text: "coffee table" is Food; "Rent paid, refund pending" is accepted as income; "Flatmate rent share" is rejected as income.
- Only English keywords are recognized.
- A description of invisible characters such as zero-width spaces is accepted.
- Duplicate age uses whole seconds (up to 1 s early).
- Raw SQL can write a NULL or malformed timestamp; a malformed one would break reads.
- Summaries and lists have no pagination, as approved.
- Windows is untested.

## L. Git and Phase 04 readiness

Branch `main`, local commit `feat: implement validated financial transaction business logic`; nothing pushed. Placeholder files for later phases remain untracked.

Ready for Phase 04: services, results and error codes. Phase 04 must add: Pydantic models with unknown fields rejected, error handlers (including the non-finite regression, A04), `GET /health`, `enable_wal` at startup, and a session dependency.
