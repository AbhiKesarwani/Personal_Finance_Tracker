# Phase 06 report: React dashboard

## A. Status
**COMPLETE on Linux with Chromium. Native Windows NOT VERIFIED.** No backend, API, schema, `openapi.json`
or SDK source change.

## B. Files
- New in `frontend/`: `package.json`, `package-lock.json`, `index.html`, `vite.config.ts`, `tsconfig.json`,
  `.env.example`, `src/`, `e2e/dashboard.e2e.mjs`.
- New: `docs/frontend-guide.md`, this report, `docs/screenshots/{desktop,mobile}.png`.
- Modified: `.github/workflows/ci.yml`, `docs/{architecture,decisions,sdk-guide}.md`, `examples/sdk_example.py`.

## C. Features
All 14 required items; the optional monthly activity chart too. Details in `frontend-guide.md`.

## D. Design decisions
- Month is chosen with two selects and arrows: `<input type="month">` is a plain text box in Firefox.
- List month filter follows the reporting month by default.
- Native `<dialog>` for modals. No icon or component library.
- Charts are a separate lazy chunk (builds: 337 kB and 452 kB, before gzip).
- `playwright-core` 1.66.1 is a dev dependency for `npm run e2e`; it downloads no browser on install.
- SDK example now uses `retries=False`; SDK defaults unchanged.

## E. API integration (real Chromium, production API, temporary seeded database)
Connected indicator; latest month 2026-12 with cards equal to the API summary; expense auto-tagged
Transport; duplicate 409 shown with input kept; income raised totals by exactly 12500.50; filters and reset;
reclassify to Travel shown as Manual in list, legend and table; delete cancelled then confirmed (204), totals
restored; a transaction added outside the page appeared by polling; empty month and empty database states;
backend stopped and restarted.

## F. Financial accuracy
Unit tests cover `0.01`, `12.50`, `999999999.99`, negative net and `90071992547409.93` (beyond float
precision). The browser check compares card values to API strings in paise and shows `999999999.99` intact.

## G. Browser results
`npm run e2e`: 15/15 steps passed, no page errors or console warnings (expected non-2xx network logs
excluded). No horizontal overflow at 375 and 768 px; desktop at 1280 px.

Defects found by the browser check or screenshots, and fixed: Escape did not close the dialog after a
rejected save; month filter overlapped the type filter; mobile category count was clipped; bold placeholders.

## H. Screenshots
`docs/screenshots/desktop.png`, `docs/screenshots/mobile.png` (synthetic data).

## I. Commands and results
| Command | Result |
|---|---|
| `npm ci` | clean install from the lockfile, 0 vulnerabilities reported |
| `npm run typecheck` | passed |
| `npm test` | 18 passed |
| `npm run build` | passed, no warnings |
| `npm run e2e` | passed |
| `env/bin/python -m pytest` | 435 passed, 1 warning (existing Starlette notice) |
| `python scripts/export_openapi.py --check` | current |
| `./generate_sdk.sh --check` | matches, 40 files |
| `python scripts/smoke_test.py --port 8001` | passed |

The SDK example is exercised by the pytest suite. Python 3.11 was not rerun: only the example's
`Configuration` arguments changed.

## J. Gates
| Gate | Result | Gate | Result |
|---|---|---|---|
| UI01 build | PASS | UI13 category totals | PASS |
| UI02 API integration | PASS | UI14 reclassify | PASS |
| UI03 connectivity | PASS | UI15 delete | PASS |
| UI04 income | PASS | UI16 refresh | PASS |
| UI05 expense | PASS | UI17 money strings | PASS |
| UI06 duplicates | PASS | UI18 states | PASS |
| UI07 listing | PASS | UI19 responsive | PASS |
| UI08 month filter | PASS | UI20 types and tests | PASS |
| UI09 type filter | PASS | UI21 browser | PASS (Chromium) |
| UI10 category filter | PASS | UI22 regressions | PASS |
| UI11 summary cards | PASS | UI23 CI ready | PASS (not yet run) |
| UI12 donut | PASS | UI24 no push or extra scope | PASS |

All results are Linux; Windows is NOT VERIFIED for every gate.

## K. Limitations
See `frontend-guide.md`. Not tested in Firefox, Safari or with a screen reader. Contrast was judged from
screenshots, not measured with a tool.

## L. Git and Phase 07
Local commit on `main`, two ahead of `origin/main`. Ready for Phase 07 (setup and run scripts, README).

## M. Launch
See "Run" in `frontend-guide.md`: API `env/bin/python main.py --port 8001`, then `npm start` in `frontend/`
with `frontend/.env.local` set to `http://localhost:8001`.

## N. Owner actions
1. Try the manual test in `frontend-guide.md`.
2. `git push origin main`, then check the Actions run: `backend` (4), `frontend` (2), `sdk-drift`.
The run for the earlier commit 056ff6f was still queued when last checked, so no CI job has passed yet.
