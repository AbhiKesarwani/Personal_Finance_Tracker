# Phase 07 report: setup, launch and documentation

## A. Status
**COMPLETE on Linux. Native Windows execution of the batch scripts NOT VERIFIED.** No product feature, UI,
schema, API or SDK change.

## B. Files
- New: `README.md` content, `setupdev.bat/.sh`, `runapplication.bat/.sh`, `run_tests.bat/.sh` (these were
  empty), `scripts/setup_app.py`, `scripts/launch.py`, this report.
- Modified: `.github/workflows/ci.yml`, `.env.example`, `docs/{architecture,decisions,frontend-guide}.md`.
- Removed (empty, unused): `openapitools.json`, `docs/testing.md`.

## C. Windows
Command Prompt: `setupdev.bat` then `runapplication.bat`. PowerShell: `.\setupdev.bat`, `.\runapplication.bat`.

## D. Linux
`./setupdev.sh` then `./runapplication.sh`.

## E. Alternate ports
`runapplication.bat --backend-port 8001` or `./runapplication.sh --backend-port 8001`; also
`--frontend-port N` and `--check`. `FINTRACK_PORT` sets the default. The launcher passes
`VITE_API_BASE_URL` as a process variable, which overrides `frontend/.env.local`.

## F. Fresh-checkout evidence (Linux)
The staged tree was exported to a directory named `fresh checkout` and the scripts were run from elsewhere,
with `env/` not activated and only system tools and Node 24 on `PATH`.

- `setupdev.sh`: environment created (through the `uv` fallback, since this machine's Python has no
  `ensurepip`), requirements, SDK, `npm ci`, database. The system's Node 18 was correctly refused first.
- `runapplication.sh --check --backend-port 8001`: health, Swagger UI, transactions, dashboard, configured
  API URL and CORS passed; also with `--frontend-port 5174`, and with a `.env.local` pointing elsewhere.
- Chromium against the launched app: dashboard "Connected" with 18 rows; Swagger lists 6 operations.
  The first probe timed out once and its cause was not captured; four later runs, three with Vite's cache
  cleared, passed.
- `examples/sdk_example.py` against that server: created, summarized, reclassified, deleted; exit 0.
- `run_tests.sh`: 435 backend and 18 frontend tests passed.

## G. Database
New database: 51 sample rows. A user row was added and setup run again: exit 0, "Existing database left as
is", 52 rows. The loader never reseeds an existing or emptied database (covered by `tests/`). The committed
sample database hash is unchanged.

The owner's `data/finance.db` was not written by this phase. It holds two rows (ids 52, 53) entered at
13:51–13:52 UTC on 31 December, before this work started.

## H. Processes
| Case | Result |
|---|---|
| Port 8000 used by another application | exit 1, nothing stopped |
| Port 5173 used by a placeholder listener | exit 1, listener still running, backend not left behind |
| Ctrl+C (SIGINT) and SIGTERM | both servers stopped, ports free |
| Frontend fails at startup (broken config) | backend stopped, exit 1 |
| Backend killed while running | frontend stopped, error reported |
| Afterwards | no leftover processes |

Readiness: the frontend starts only after `/health` returns `{"status":"ok"}` and the schema title is
FinTrack (60 s limit; frontend 90 s).

## I. Regressions
| Command | Result |
|---|---|
| `python -m pytest` (3.12) | 435 passed, 1 warning (existing Starlette notice) |
| `npm run typecheck`, `npm test`, `npm run build` | passed, 18 tests, no warnings |
| `export_openapi.py --check`, `generate_sdk.sh --check`, `smoke_test.py --port 8001` | passed |

Python 3.11 was not run locally in this phase (requirements resolve on 3.11.15); CI covers it.
`npm run e2e` was not rerun; frontend code is unchanged.

## J. Gates
| Gate | Result | Gate | Result |
|---|---|---|---|
| OPS01 setupdev.bat | PASS (implemented) | OPS12 alternate port | PASS |
| OPS02 runapplication.bat | PASS (implemented) | OPS13 occupied ports | PASS |
| OPS03 Linux setup | PASS | OPS14 cleanup | PASS |
| OPS04 Linux launch | PASS | OPS15 fresh checkout | PASS |
| OPS05 spaces in path | PASS | OPS16 README | PASS |
| OPS06 new database | PASS | OPS17 CI runs batch scripts | PASS (configured) |
| OPS07 data preserved | PASS | OPS18 native Windows | **NOT VERIFIED** |
| OPS08 SDK install | PASS | OPS19 regressions | PASS |
| OPS09 npm ci | PASS | OPS20 audit | PASS, one note in L |
| OPS10 readiness | PASS | OPS21 no push or scope | PASS |
| OPS11 concurrent | PASS | | |

OPS01–OPS14 results are Linux behavior or implementation only.

## K. CI
Run for `032c484` (Phases 05 and 06): **all 7 jobs passed**, including `backend` on Windows 3.11 and 3.12,
`frontend` on Windows and `sdk-drift`. This is native Windows evidence for the backend, SDK and frontend,
not for the batch scripts.

New jobs, not yet run:
- `app-windows`: checkout into `fin track`, `setupdev.bat` twice with a data check between, then
  `runapplication.bat --check` on default and alternate ports, and an occupied-port refusal.
- `app-linux`: the same flow with the shell scripts.

Earlier runs stayed queued for up to about 3 hours before succeeding. If one does again: check
githubstatus.com, and repository Settings → Actions → General (actions allowed); cancel and use "Re-run all
jobs" rather than pushing again.

## L. Risks
- The batch files have never executed on Windows; `app-windows` is their first run.
- On Windows, forcibly killing the launcher process (not Ctrl+C or closing the window) can leave the servers
  running.
- Setup needs network access to PyPI and npm.
- Audit: no database (other than the sample), PDF, environment file or key pattern in history. An older
  public commit still contains a one-line note mentioning an "HR email" and a different assignment title; it
  was removed from the current files. Removing it from history would need a rewrite, which was not done.

## M. Git and Phase 08
Local commit on `main`, one ahead of `origin/main`. Ready for Phase 08 once CI is green.

## N. Owner actions
1. `git push origin main`
2. In GitHub Actions, check all jobs, especially `app-windows` and `app-linux`. Report any failure.
3. After `app-windows` passes, Windows support of the scripts can be stated as verified.
