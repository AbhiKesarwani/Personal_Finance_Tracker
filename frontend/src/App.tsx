import { lazy, Suspense, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { API_BASE_URL } from './api/client'
import { parseError } from './api/errors'
import { AddTransactionForm } from './components/AddTransactionForm'
import { CategoryTable, MonthPicker, SummaryCards } from './components/Overview'
import { Loading, LoadError } from './components/States'
import { DeleteDialog, ReclassifyDialog } from './components/TransactionDialogs'
import { Transactions } from './components/Transactions'
import { useHealth, useSummary } from './hooks/queries'
import type { Transaction } from './types/api'
import { DEFAULT_FILTERS, type Filters } from './utils/categories'
import { currentUtcMonth, emptyMonth, initialMonth, monthLabel } from './utils/months'

// Charts are the largest dependency; load them after the page.
const ExpenseBreakdown = lazy(() => import('./components/Charts').then((m) => ({ default: m.ExpenseBreakdown })))
const MonthlyActivity = lazy(() => import('./components/Charts').then((m) => ({ default: m.MonthlyActivity })))

type Dialog = { kind: 'add' } | { kind: 'reclassify' | 'delete'; transaction: Transaction } | null

function Connection() {
  const health = useHealth()
  let state = { tone: 'pending', text: 'Checking connection…' }
  if (health.isError) {
    const error = parseError(health.error)
    state = { tone: 'down', text: error.status === null ? 'Backend unreachable'
      : error.code === 'DATABASE_BUSY' ? 'Database busy' : 'Database unavailable' }
  } else if (health.data) state = { tone: 'up', text: 'Connected' }
  return <p className={`connection ${state.tone}`} role="status" title={API_BASE_URL}><span aria-hidden="true" />{state.text}</p>
}

export function App() {
  const summary = useSummary()
  const client = useQueryClient()
  const [chosen, setChosen] = useState<string | null>(null)
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS)
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState('')

  // Pin the initial month once, so later data changes never move the user elsewhere.
  if (chosen === null && summary.data) setChosen(initialMonth(summary.data.months))
  const month = chosen ?? (summary.isError ? currentUtcMonth() : null)

  const months = summary.data?.months ?? []
  const selected = summary.data && month
    ? months.find((m) => m.month === month) ?? emptyMonth(month)
    : undefined
  const dataYears = months.map((m) => Number(m.month.slice(0, 4)))
  const thisYear = Number(currentUtcMonth().slice(0, 4))
  const first = Math.min(thisYear - 2, ...dataYears)
  const last = Math.max(thisYear + 1, ...dataYears)
  const years = Array.from({ length: last - first + 1 }, (_, i) => first + i)

  const close = () => setDialog(null)
  const done = (message: string) => { setNotice(message); close() }

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <h1>Fin<span>Track</span></h1>
          <p>Personal income and expense tracker</p>
        </div>
        <div className="topbar-actions">
          <Connection />
          <button type="button" className="button on-dark" onClick={() => void client.invalidateQueries()}>Refresh</button>
          <button type="button" className="button accent" onClick={() => { setNotice(''); setDialog({ kind: 'add' }) }}>+ Add transaction</button>
        </div>
      </header>

      <main>
        <div className="notice" role="status">
          {notice && <p>✓ {notice} <button type="button" className="icon-button" aria-label="Dismiss" onClick={() => setNotice('')}>×</button></p>}
        </div>

        <div className="section-head">
          <div>
            <h2>{month ? monthLabel(month) : 'Overview'}</h2>
            <p className="hint">Reporting months and times are in UTC.</p>
          </div>
          {month && <MonthPicker month={month} years={years} onChange={setChosen} />}
        </div>

        {summary.isError && <LoadError what="Summary" error={summary.error} stale={!!summary.data} onRetry={() => void summary.refetch()} />}
        <SummaryCards summary={selected} />
        {summary.isPending && <Loading what="summary" />}

        {selected && (
          <Suspense fallback={<Loading what="charts" />}>
            <div className="grid">
              <ExpenseBreakdown summary={selected} />
              <CategoryTable summary={selected} />
              <MonthlyActivity months={months} />
            </div>
          </Suspense>
        )}

        <Transactions
          filters={filters} reportingMonth={month} months={months.map((m) => m.month)} onFilters={setFilters}
          onReclassify={(transaction) => { setNotice(''); setDialog({ kind: 'reclassify', transaction }) }}
          onDelete={(transaction) => { setNotice(''); setDialog({ kind: 'delete', transaction }) }}
        />
      </main>

      {dialog?.kind === 'add' && (
        <AddTransactionForm
          onClose={close}
          onCreated={(t) => {
            if (t.timestamp) setChosen(t.timestamp.slice(0, 7)) // show the month it landed in
            setFilters(DEFAULT_FILTERS)
            done(`Saved ${t.description}. Category: ${t.category} (automatic).`)
          }}
        />
      )}
      {dialog?.kind === 'reclassify' && <ReclassifyDialog transaction={dialog.transaction} onClose={close} onDone={done} />}
      {dialog?.kind === 'delete' && <DeleteDialog transaction={dialog.transaction} onClose={close} onDone={done} />}
    </>
  )
}
