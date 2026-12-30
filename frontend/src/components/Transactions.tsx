import type { TransactionFilters } from '../api/client'
import { useTransactions } from '../hooks/queries'
import type { Transaction, TransactionType } from '../types/api'
import { categoriesFor, changeFilters, DEFAULT_FILTERS, type Filters } from '../utils/categories'
import { formatINR } from '../utils/money'
import { formatTimestamp, monthLabel } from '../utils/months'
import { Loading, LoadError } from './States'

interface Props {
  filters: Filters
  reportingMonth: string | null
  months: string[]
  onFilters: (filters: Filters) => void
  onReclassify: (transaction: Transaction) => void
  onDelete: (transaction: Transaction) => void
}

export function Transactions({ filters, reportingMonth, months, onFilters, onReclassify, onDelete }: Props) {
  const month = filters.month === 'reporting' ? reportingMonth : filters.month === 'all' ? null : filters.month
  const query: TransactionFilters = {
    month: month ?? undefined, transaction_type: filters.type, category: filters.category,
  }
  const list = useTransactions(query, filters.month !== 'reporting' || reportingMonth !== null)
  const update = (change: Partial<Filters>) => onFilters(changeFilters(filters, change))
  const narrowed = filters.type !== undefined || filters.category !== undefined

  return (
    <section className="card">
      <div className="section-head">
        <h2>Transactions</h2>
        <p className="count" role="status">
          {list.data ? `${list.data.length} transaction${list.data.length === 1 ? '' : 's'}` : ''}
        </p>
      </div>
      <div className="filters">
        <label className="field">
          <span>Month</span>
          <select value={filters.month} onChange={(e) => update({ month: e.target.value })}>
            <option value="reporting">Reporting month{reportingMonth ? ` (${monthLabel(reportingMonth)})` : ''}</option>
            <option value="all">All months</option>
            {months.map((value) => <option key={value} value={value}>{monthLabel(value)}</option>)}
          </select>
        </label>
        <label className="field">
          <span>Type</span>
          <select value={filters.type ?? ''} onChange={(e) => update({ type: (e.target.value || undefined) as TransactionType | undefined })}>
            <option value="">All types</option>
            <option value="income">Income</option>
            <option value="expense">Expense</option>
          </select>
        </label>
        <label className="field">
          <span>Category</span>
          <select value={filters.category ?? ''} onChange={(e) => update({ category: e.target.value || undefined })}>
            <option value="">All categories</option>
            {categoriesFor(filters.type).map((value) => <option key={value}>{value}</option>)}
          </select>
        </label>
        <button type="button" className="button" onClick={() => onFilters(DEFAULT_FILTERS)}>Reset filters</button>
      </div>

      {list.isError && <LoadError what="Transactions" error={list.error} stale={!!list.data} onRetry={() => void list.refetch()} />}
      {list.isPending && !list.isError && <Loading what="transactions" />}
      {list.data?.length === 0 && (
        <p className="placeholder">
          {narrowed ? 'No transactions match these filters.'
            : month ? `No transactions in ${monthLabel(month)}.`
              : 'No transactions yet. Add your first one.'}
        </p>
      )}
      {!!list.data?.length && (
        <table className="transactions">
          <thead>
            <tr>
              <th scope="col">Description</th><th scope="col">Date and time</th><th scope="col">Type</th>
              <th scope="col" className="number">Amount</th><th scope="col">Category</th><th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {list.data.map((t) => (
              <tr key={t.id}>
                <th scope="row" className="description">{t.description}</th>
                <td data-label="Date">{formatTimestamp(t.timestamp)}</td>
                <td data-label="Type">
                  <span className={`pill ${t.transaction_type}`}>{t.transaction_type === 'income' ? '↓ Income' : '↑ Expense'}</span>
                </td>
                <td data-label="Amount" className={`number amount ${t.transaction_type}`}>{formatINR(t.amount)}</td>
                <td data-label="Category">
                  <span>{t.category} <span className={`tag ${t.auto_tagged ? '' : 'manual'}`}>{t.auto_tagged ? 'Auto' : 'Manual'}</span></span>
                </td>
                <td className="actions">
                  <button type="button" className="button small" onClick={() => onReclassify(t)} aria-label={`Reclassify ${t.description}`}>Reclassify</button>
                  <button type="button" className="button small danger-text" onClick={() => onDelete(t)} aria-label={`Delete ${t.description}`}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
