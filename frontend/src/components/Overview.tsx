import type { MonthSummary } from '../types/api'
import { formatINR } from '../utils/money'
import { MONTH_NAMES, monthLabel, shiftMonth } from '../utils/months'

export function MonthPicker({ month, years, onChange }:
  { month: string; years: number[]; onChange: (month: string) => void }) {
  const [year, number] = month.split('-')
  return (
    <div className="month-picker" role="group" aria-label="Reporting month (UTC)">
      <button type="button" className="icon-button" aria-label="Previous month" onClick={() => onChange(shiftMonth(month, -1))}>‹</button>
      <select aria-label="Month" value={number} onChange={(e) => onChange(`${year}-${e.target.value}`)}>
        {MONTH_NAMES.map((name, index) => (
          <option key={name} value={String(index + 1).padStart(2, '0')}>{name}</option>
        ))}
      </select>
      <select aria-label="Year" value={year} onChange={(e) => onChange(`${e.target.value}-${number}`)}>
        {[...new Set([...years, Number(year)])].sort().map((value) => <option key={value}>{value}</option>)}
      </select>
      <button type="button" className="icon-button" aria-label="Next month" onClick={() => onChange(shiftMonth(month, 1))}>›</button>
    </div>
  )
}

/** summary is undefined while unknown: a dash is shown, never a zero. */
export function SummaryCards({ summary }: { summary: MonthSummary | undefined }) {
  const negative = summary?.net_balance.startsWith('-')
  const cards = [
    { key: 'income', label: 'Total income', icon: '↓', value: summary?.total_income },
    { key: 'expense', label: 'Total expenses', icon: '↑', value: summary?.total_expenses },
    { key: negative ? 'net negative' : 'net', label: 'Net balance', icon: '=', value: summary?.net_balance },
  ]
  return (
    <div className="cards">
      {cards.map((card) => (
        <section key={card.label} className={`card stat ${card.key}`} aria-label={card.label}>
          <h3><span aria-hidden="true" className="stat-icon">{card.icon}</span>{card.label}</h3>
          <p className="stat-value">{card.value === undefined ? '—' : formatINR(card.value)}</p>
          {card.label === 'Net balance' && negative && <p className="hint">Expenses exceed income</p>}
        </section>
      ))}
    </div>
  )
}

export function CategoryTable({ summary }: { summary: MonthSummary }) {
  return (
    <section className="card categories">
      <h2>Category summary</h2>
      {summary.categories.length === 0 ? (
        <p className="placeholder">No transactions in {monthLabel(summary.month)}.</p>
      ) : (
        <div className="table-scroll">
          <table className="compact">
            <thead><tr><th scope="col">Category</th><th scope="col">Type</th><th scope="col" className="number">Total</th><th scope="col" className="number">Count</th></tr></thead>
            <tbody>
              {summary.categories.map((row) => (
                <tr key={`${row.transaction_type}-${row.category}`}>
                  <th scope="row">{row.category}</th>
                  <td><span className={`pill ${row.transaction_type}`}>{row.transaction_type === 'income' ? 'Income' : 'Expense'}</span></td>
                  <td className="number">{formatINR(row.total)}</td>
                  <td className="number">{row.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
