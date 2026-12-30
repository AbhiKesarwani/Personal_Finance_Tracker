import type { MonthSummary } from '../types/api'

export const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
  'September', 'October', 'November', 'December']

export const currentUtcMonth = (now = new Date()) => now.toISOString().slice(0, 7)

/** Latest month with transactions, otherwise the current UTC month. */
export const initialMonth = (months: MonthSummary[], now = new Date()) =>
  months.map((m) => m.month).sort().at(-1) ?? currentUtcMonth(now)

export function shiftMonth(month: string, delta: number): string {
  const [year, number] = month.split('-').map(Number)
  const index = year * 12 + number - 1 + delta
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, '0')}`
}

export const monthLabel = (month: string) => `${MONTH_NAMES[Number(month.slice(5)) - 1]} ${month.slice(0, 4)}`

export const emptyMonth = (month: string): MonthSummary =>
  ({ month, total_income: '0.00', total_expenses: '0.00', net_balance: '0.00', categories: [] })

export function formatTimestamp(timestamp: string | null): string {
  if (!timestamp) return 'No date'
  return `${new Intl.DateTimeFormat('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    hourCycle: 'h23', timeZone: 'UTC',
  }).format(new Date(timestamp))} UTC`
}
