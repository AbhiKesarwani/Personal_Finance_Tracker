// Real browser check: production API on a temporary seeded database + the Vite dev server.
// Run from frontend/:  npm run e2e   (project venv and a Playwright Chromium required:
// npx playwright-core install chromium). Port 5173 must be free; the API gets a free port.
// SCREENSHOTS=<dir> saves desktop and mobile images.
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const frontend = resolve(fileURLToPath(import.meta.url), '../..')
const root = resolve(frontend, '..')
const python = process.env.PYTHON
  ?? join(root, 'env', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const APP = 'http://localhost:5173'
const temp = mkdtempSync(join(tmpdir(), 'fintrack-e2e-'))
const children = []
let step = 0
const ok = (text) => console.log(`${String(++step).padStart(2)}. ${text}`)

const freePort = () => new Promise((done) => {
  const server = createServer().listen(0, '127.0.0.1', () => {
    const { port } = server.address()
    server.close(() => done(port))
  })
})

function start(command, args, options) {
  const child = spawn(command, args, { stdio: 'ignore', ...options })
  children.push(child)
  return child
}

async function waitFor(url) {
  for (let i = 0; i < 150; i++) {
    try { if ((await fetch(url)).ok) return } catch { /* not up yet */ }
    await new Promise((done) => setTimeout(done, 100))
  }
  throw new Error(`no answer from ${url}`)
}

async function startApi(database, port) {
  const env = { ...process.env, FINTRACK_DATABASE_PATH: database }
  const child = start(python, ['main.py', '--port', String(port)], { cwd: root, env })
  await waitFor(`http://127.0.0.1:${port}/health`)
  return child
}

const stop = (child) => new Promise((done) => {
  if (child.exitCode !== null || child.signalCode !== null) return done()
  child.once('exit', done)
  child.kill()
})

function seed(database) {
  const env = { ...process.env, FINTRACK_DATABASE_PATH: database }
  execFileSync(python, ['scripts/seed_database.py', '--runtime'], { cwd: root, env, stdio: 'ignore' })
}

const paise = (text) => BigInt(text.replace(/[^\d-]/g, ''))

let browser
try {
  assert(existsSync(python), `no Python at ${python}; set PYTHON`)
  await assert.rejects(fetch(APP), 'port 5173 is in use; stop that server first')
  const database = join(temp, 'finance.db')
  seed(database)
  const port = await freePort()
  const api = `http://127.0.0.1:${port}`
  let backend = await startApi(database, port)
  start(process.execPath, [join(frontend, 'node_modules/vite/bin/vite.js')],
    { cwd: frontend, env: { ...process.env, VITE_API_BASE_URL: api } })
  await waitFor(APP)

  browser = await chromium.launch()
  const context = await browser.newContext({ viewport: { width: 1280, height: 1000 } })
  const page = await context.newPage()
  const problems = []
  page.on('pageerror', (error) => problems.push(error.message))
  page.on('console', (message) => {
    // Chromium logs every non-2xx response; those are asserted through the UI instead.
    if (['error', 'warning'].includes(message.type()) && !message.text().startsWith('Failed to load resource')) {
      problems.push(message.text())
    }
  })
  const writes = []
  page.on('request', (r) => { if (!['GET', 'OPTIONS'].includes(r.method())) writes.push(r.method()) })

  const card = async (name) => (await page.getByRole('region', { name }).locator('.stat-value').textContent()).trim()
  const rowFor = (text) => page.locator('.transactions tbody tr').filter({ hasText: text })
  const dialog = page.getByRole('dialog')
  const serverMonth = async (month) =>
    (await (await fetch(`${api}/transactions/summary?month=${month}`)).json()).months[0]

  await page.goto(APP)
  await page.getByText('Connected', { exact: true }).waitFor()
  ok('dashboard opens and reports the backend connected')

  const latest = (await (await fetch(`${api}/transactions/summary`)).json()).months[0]
  const month = latest.month
  await page.locator('.transactions tbody tr').first().waitFor()
  assert.equal(paise(await card('Total income')), paise(latest.total_income))
  assert.equal(paise(await card('Total expenses')), paise(latest.total_expenses))
  assert.equal(paise(await card('Net balance')), paise(latest.net_balance))
  await page.locator('.donut path.recharts-sector').first().waitFor()
  ok(`latest seeded month ${month} selected; cards equal the API summary; donut drawn`)
  if (process.env.SCREENSHOTS) await page.screenshot({ path: join(process.env.SCREENSHOTS, 'desktop.png') })
  // The activity tooltip shows the API's exact figures, not the axis approximation.
  await page.locator('.activity path.recharts-rectangle').last().hover()
  const tooltip = page.locator('.activity .recharts-tooltip-wrapper')
  await tooltip.getByText(/₹[\d,]+\.\d{2}/).first().waitFor()
  assert.equal(paise((await tooltip.textContent()).match(/Expenses : (₹[\d,.]+)/)[1]), paise(latest.total_expenses))
  await page.mouse.move(0, 0)
  const before = paise(await card('Total expenses'))

  async function add(kind, description, amount) {
    await page.getByRole('button', { name: '+ Add transaction' }).click()
    await dialog.getByText(kind, { exact: true }).click()
    await dialog.getByLabel('Description').fill(description)
    await dialog.getByLabel('Amount (₹)').fill(amount)
    await dialog.getByRole('button', { name: 'Save transaction' }).click()
  }

  await add('Expense', 'Uber ride to airport', '350.25')
  await page.getByText('Category: Transport (automatic)').waitFor()
  await rowFor('Uber ride to airport').getByText('Auto', { exact: true }).waitFor()
  ok('expense added; Transport assigned automatically')

  await add('Expense', 'Uber ride to airport', '350.25')
  await dialog.getByRole('alert').getByText('within the last 60 seconds. No second copy was created').waitFor()
  assert.equal(await dialog.getByLabel('Amount (₹)').inputValue(), '350.25')
  await page.keyboard.press('Escape')
  await dialog.waitFor({ state: 'detached' })
  assert.equal(await page.evaluate(() => document.activeElement?.textContent), '+ Add transaction')
  assert.equal(await rowFor('Uber ride to airport').count(), 1)
  ok('duplicate rejected with a message, input kept; Escape closes and restores focus')

  const current = new Date().toISOString().slice(0, 7)
  const incomeBefore = paise(await card('Total income'))
  await add('Income', 'Freelance project payment', '12500.50')
  await page.getByText('Saved Freelance project payment').waitFor()
  const shown = (await serverMonth(current))
  await page.waitForFunction((expected) =>
    document.querySelector('[aria-label="Total income"] .stat-value').textContent.replace(/[^\d]/g, '') === expected,
  String(paise(shown.total_income)))
  assert.equal(paise(await card('Total income')), incomeBefore + 1250050n)
  assert.equal(paise(await card('Total expenses')), before + 35025n)
  assert.equal(paise(await card('Net balance')), paise(shown.net_balance))
  ok('income added; totals moved by exactly the added amounts')

  await page.locator('.filters').getByRole('combobox', { name: /^Type/ }).selectOption('expense')
  await page.locator('.filters').getByRole('combobox', { name: /^Category/ }).selectOption('Transport')
  await rowFor('Uber ride to airport').waitFor()
  await rowFor('Freelance project payment').waitFor({ state: 'detached' })
  for (const text of await page.locator('.transactions tbody tr').allTextContents()) {
    assert.match(text, /Expense/)
    assert.match(text, /Transport/)
  }
  await page.locator('.filters').getByRole('combobox', { name: /^Type/ }).selectOption('income')
  assert.equal(await page.locator('.filters').getByRole('combobox', { name: /^Category/ }).inputValue(), '')
  const monthFilter = page.locator('.filters select').first()
  await page.getByRole('button', { name: 'Reset filters' }).click()
  const oldest = (await (await fetch(`${api}/transactions/summary`)).json()).months.at(-1).month
  const expected = await (await fetch(`${api}/transactions/?month=${oldest}`)).json()
  await monthFilter.selectOption(oldest)
  await page.getByText(`${expected.length} transactions`, { exact: true }).waitFor()
  const [year, number] = oldest.split('-')
  const shortName = new Date(Date.UTC(year, number - 1)).toLocaleString('en-US', { month: 'short', timeZone: 'UTC' })
  for (const text of await page.locator('.transactions tbody tr').allTextContents()) {
    assert.match(text, new RegExp(`${shortName}\\w* ${year}`))
  }
  await monthFilter.selectOption('all')
  await page.getByRole('button', { name: 'Reset filters' }).click()
  assert.equal(await page.locator('.filters select').first().inputValue(), 'reporting')
  ok('month, type and category filters work; incompatible category cleared; reset restores defaults')

  await rowFor('Uber ride to airport').getByRole('button', { name: /Reclassify/ }).click()
  assert.equal(await dialog.getByRole('option', { name: 'Salary' }).count(), 0)
  await dialog.getByLabel('New category').selectOption('Travel')
  await dialog.getByRole('button', { name: 'Save category' }).click()
  await rowFor('Uber ride to airport').getByText('Manual', { exact: true }).waitFor()
  await page.locator('.legend li').filter({ hasText: 'Travel' }).waitFor()
  await page.locator('table.compact').first().getByRole('rowheader', { name: 'Travel' }).waitFor()
  ok('reclassified to Travel; Manual status, legend and category summary updated')

  await rowFor('Uber ride to airport').getByRole('button', { name: /Delete/ }).click()
  assert.match(await dialog.textContent(), /Uber ride to airport.*₹350\.25/)
  const writesBefore = writes.length
  await dialog.getByRole('button', { name: 'Cancel' }).click()
  assert.equal(writes.length, writesBefore)
  await rowFor('Uber ride to airport').getByRole('button', { name: /Delete/ }).click()
  await dialog.getByRole('button', { name: 'Delete', exact: true }).click()
  await rowFor('Uber ride to airport').waitFor({ state: 'detached' })
  await page.waitForFunction((expected) =>
    document.querySelector('[aria-label="Total expenses"] .stat-value').textContent.replace(/[^\d]/g, '') === expected,
  String(before))
  ok('delete needs confirmation; row removed and expense total restored')

  const external = await fetch(`${api}/transactions/`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ description: 'Added outside the page', amount: '0.01', transaction_type: 'expense' }),
  })
  assert.equal(external.status, 201)
  await rowFor('Added outside the page').waitFor({ timeout: 8000 })
  ok('a change made elsewhere appears by polling, without reload')

  await page.getByLabel('Year').selectOption({ index: 0 })
  await page.getByText(/No expenses in .* so there is no chart/).waitFor()
  assert.equal(await card('Total income'), '₹0.00')
  assert.equal(await card('Net balance'), '₹0.00')
  assert.equal(await page.locator('.transactions tbody tr').count(), 0)
  ok('month without data shows zero totals and empty states')

  await page.reload()
  await page.locator('.transactions tbody tr').first().waitFor()
  await page.setViewportSize({ width: 375, height: 812 })
  const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  await page.locator('.donut path.recharts-sector').first().waitFor()
  await page.locator('.activity path.recharts-rectangle').first().waitFor()
  assert.equal(await overflow(), 0)
  assert.equal(await page.locator('.table-scroll').first().evaluate((el) => el.scrollWidth - el.clientWidth), 0)
  if (process.env.SCREENSHOTS) await page.screenshot({ path: join(process.env.SCREENSHOTS, 'mobile.png') })
  await page.getByRole('button', { name: '+ Add transaction' }).click()
  if (process.env.SCREENSHOTS) await page.screenshot({ path: join(process.env.SCREENSHOTS, 'mobile-form.png') })
  await page.keyboard.press('Escape')
  await add('Expense', 'x'.repeat(255), '999999999.99')
  await page.getByText(/^✓ Saved x/).waitFor()
  await page.locator('.legend li').first().waitFor()
  assert.equal(await overflow(), 0)
  assert.match(await rowFor('xxxx').textContent(), /₹99,99,99,999\.99/)
  await page.setViewportSize({ width: 768, height: 1024 })
  assert.equal(await overflow(), 0)
  ok('no horizontal overflow at 375 or 768 px, including a 255-character description and the largest amount')

  assert.deepEqual(problems, [])
  ok('no page errors or console warnings')

  await stop(backend)
  await page.getByText('Backend unreachable').waitFor({ timeout: 15000 })
  await page.getByText('Summary may be out of date').waitFor({ timeout: 15000 })
  ok('backend stopped: indicator changes and data is marked as possibly stale')
  await page.reload()
  await page.getByText('Summary could not be loaded').waitFor({ timeout: 15000 })
  assert.equal(await card('Total income'), '—')
  backend = await startApi(database, port)
  await page.getByText('Connected', { exact: true }).waitFor({ timeout: 15000 })
  await page.locator('.transactions tbody tr').first().waitFor({ timeout: 15000 })
  ok('no fabricated zeros while down; recovers when the backend returns')

  const empty = join(temp, 'empty.db')
  execFileSync(python, ['-m', 'alembic', 'upgrade', 'head'],
    { cwd: root, env: { ...process.env, FINTRACK_DATABASE_PATH: empty }, stdio: 'ignore' })
  await stop(backend)
  await startApi(empty, port)
  await page.reload()
  await page.getByRole('heading', { level: 2, name: new RegExp(String(new Date().getUTCFullYear())) }).waitFor()
  await page.getByText(/No transactions in/).first().waitFor()
  ok('empty database opens on the current UTC month')
  console.log('BROWSER CHECK PASSED')
} finally {
  await browser?.close()
  await Promise.all(children.map(stop))
  rmSync(temp, { recursive: true, force: true })
}
