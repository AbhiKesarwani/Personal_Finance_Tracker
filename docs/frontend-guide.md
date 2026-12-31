# FinTrack dashboard

A single-page React and TypeScript app in `frontend/`. It reads and writes only through the FinTrack API.

## Run

The usual way is `./setupdev.sh` once, then `./runapplication.sh --backend-port 8001` (see the README). To run the
frontend by hand in two terminals, from the repository root:

This machine's port 8000 is taken, so the API runs on 8001. First time only:

```
env/bin/python -m pip install -r requirements.txt
env/bin/python scripts/seed_database.py --runtime     # skip if data/finance.db exists
cd frontend && npm ci && cd ..
printf 'VITE_API_BASE_URL=http://localhost:8001\n' > frontend/.env.local
```

Then:

```
env/bin/python main.py --port 8001                    # terminal 1
cd frontend && npm start                              # terminal 2: http://localhost:5173
```

Requires Node 22.12+ or 24 (developed on 24.18.0). Without `VITE_API_BASE_URL` the app uses
`http://localhost:8000`. Vite reads it at start, so restart after changing it. Port 5173 is strict because
the API's CORS list names it.

| Command (in `frontend/`) | Purpose |
|---|---|
| `npm start` | development server |
| `npm test` | Vitest suite |
| `npm run typecheck` | TypeScript only |
| `npm run build` | type check and production build into `dist/` |
| `npm run preview` | serve the build on 5173 |
| `npm run e2e` | real-browser check (below) |

## Features

Add income or expense (category assigned by the server); list with month, type and category filters; monthly
income, expense and net cards; expense donut with amounts and percentages; category totals; six-month
income and expense bars; reclassify; delete with confirmation; connection indicator from `/health`.

The dashboard opens on the latest month with data, otherwise the current UTC month. The list follows that
reporting month unless you choose "All months" or another month. After adding, it shows the month the new
transaction landed in.

## Structure

`src/api` (Axios client, error parsing), `src/hooks` (queries and mutations), `src/components`,
`src/utils` (money, months, categories), `src/types` (mirrors `openapi.json`). The category list is a copy of
the backend registry; a test compares it with `openapi.json`.

## Refresh

TanStack Query polls summary, list and health every 5 seconds while the tab is visible, and refetches after
every write. This is near-real-time polling, not push. Writes are never retried automatically; failed reads
are retried once for connection or server errors. Requests time out after 10 seconds.

## Money

Amounts stay decimal strings from input to display. Totals come from `/transactions/summary`; the browser
does not add amounts. Indian grouping is applied to the string, and percentages use integer paise
(`BigInt`). Only chart geometry and axis labels use floating-point approximations.

## Browser check

`npm run e2e` starts the API on a temporary seeded database and Vite on 5173, drives Chromium through the
main flows, and stops what it started. It needs the project venv (or `PYTHON=...`), a free port 5173, and
once: `npx playwright-core install chromium`. It does not touch `data/`.

## Manual test

1. Open http://localhost:5173: "Connected", latest month selected.
2. Add expense "Uber ride" 350.25: category Transport, tagged Auto.
3. Submit the same again: duplicate message, nothing added.
4. Reclassify it to Travel: tag becomes Manual, chart and table update.
5. Filter by type and category, then Reset.
6. Delete it: confirm, totals return.
7. Stop the backend: "Backend unreachable" within about 15 seconds.

## Known limitations

- The list is not paginated.
- All months of the summary are fetched on each poll.
- Months outside the year list's range are reached with the arrow buttons.
- Month names and number format are English and Indian only; times are shown in UTC.
- A transaction with no timestamp (written outside the API) shows "No date".
- Tested in Chromium only.

![Desktop](screenshots/desktop.png)

Mobile: [screenshots/mobile.png](screenshots/mobile.png).
