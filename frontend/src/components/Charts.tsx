// Chart geometry uses Number() approximations; every printed amount is the API's exact string.
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { MonthSummary } from '../types/api'
import { categoryColour } from '../utils/categories'
import { compactINR, formatINR, percentOf } from '../utils/money'
import { monthLabel } from '../utils/months'

export function ExpenseBreakdown({ summary }: { summary: MonthSummary }) {
  const rows = summary.categories
    .filter((row) => row.transaction_type === 'expense')
    .sort((a, b) => Number(b.total) - Number(a.total))
  const data = rows.map((row) => ({ name: row.category, value: Number(row.total), exact: row.total }))

  return (
    <section className="card expenses">
      <h2>Expense breakdown</h2>
      {rows.length === 0 ? (
        <p className="placeholder">No expenses in {monthLabel(summary.month)}, so there is no chart.</p>
      ) : (
        <div className="breakdown">
          <div className="donut" aria-hidden="true">
            <ResponsiveContainer width="100%" height={220}>
              <PieChart accessibilityLayer={false}>
                <Pie data={data} dataKey="value" nameKey="name" innerRadius={62} outerRadius={100} isAnimationActive={false} rootTabIndex={-1}>
                  {data.map((entry) => <Cell key={entry.name} fill={categoryColour(entry.name)} />)}
                </Pie>
                <Tooltip formatter={(_value, _name, item) => formatINR(String((item.payload as { exact: string }).exact))} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="legend" aria-label="Expenses by category">
            {rows.map((row) => (
              <li key={row.category}>
                <span className="swatch" style={{ background: categoryColour(row.category) }} aria-hidden="true" />
                <span className="legend-name">{row.category}</span>
                <span className="number">{formatINR(row.total)}</span>
                <span className="percent">{percentOf(row.total, summary.total_expenses)}%</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

export function MonthlyActivity({ months }: { months: MonthSummary[] }) {
  const recent = [...months].sort((a, b) => a.month.localeCompare(b.month)).slice(-6)
  if (recent.length === 0) return null
  const data = recent.map((m) => ({ month: `${monthLabel(m.month).slice(0, 3)} ${m.month.slice(0, 4)}`, Income: Number(m.total_income), Expenses: Number(m.total_expenses),
    exact: { Income: m.total_income, Expenses: m.total_expenses } }))

  return (
    <section className="card activity">
      <h2>Monthly activity <span className="hint">latest {recent.length} months with data</span></h2>
      <div aria-hidden="true">
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={data} accessibilityLayer={false}>
            <CartesianGrid vertical={false} stroke="#e5e8ec" />
            <XAxis dataKey="month" tickLine={false} fontSize={12} />
            <YAxis tickFormatter={compactINR} width={58} tickLine={false} axisLine={false} fontSize={12} />
            <Tooltip formatter={(_value, name, item) =>
              formatINR((item.payload as (typeof data)[number]).exact[name as 'Income' | 'Expenses'])} />
            <Legend />
            <Bar dataKey="Income" fill="#20805A" isAnimationActive={false} maxBarSize={32} />
            <Bar dataKey="Expenses" fill="#B4533B" isAnimationActive={false} maxBarSize={32} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details>
        <summary>Show as a table</summary>
        <div className="table-scroll">
          <table className="compact">
            <thead><tr><th scope="col">Month</th><th scope="col" className="number">Income</th><th scope="col" className="number">Expenses</th><th scope="col" className="number">Net</th></tr></thead>
            <tbody>
              {recent.map((m) => (
                <tr key={m.month}>
                  <th scope="row">{monthLabel(m.month)}</th>
                  <td className="number">{formatINR(m.total_income)}</td>
                  <td className="number">{formatINR(m.total_expenses)}</td>
                  <td className="number">{formatINR(m.net_balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  )
}
