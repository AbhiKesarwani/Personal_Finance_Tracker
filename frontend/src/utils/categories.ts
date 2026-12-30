import type { TransactionType } from '../types/api'

// Copy of app/core/categories.py; categories.test.ts checks it against openapi.json.
export const CATEGORIES: Record<TransactionType, readonly string[]> = {
  expense: ['Food', 'Transport', 'Travel', 'Rent', 'Utilities', 'Shopping', 'Entertainment', 'Health',
    'Education', 'Other'],
  income: ['Salary', 'Business & Freelance', 'Investment', 'Rental Income', 'Refund', 'Other'],
}

export const ALL_CATEGORIES: readonly string[] = [...new Set([...CATEGORIES.expense, ...CATEGORIES.income])]

export const categoriesFor = (type?: TransactionType) => (type ? CATEGORIES[type] : ALL_CATEGORIES)

/** Month filter: follow the reporting month, show every month, or one specific month. */
export interface Filters {
  month: 'reporting' | 'all' | (string & {})
  type?: TransactionType
  category?: string
}

export const DEFAULT_FILTERS: Filters = { month: 'reporting' }

/** Applies a change and drops a category that the new type does not allow. */
export function changeFilters(filters: Filters, change: Partial<Filters>): Filters {
  const next = { ...filters, ...change }
  if (next.category && !categoriesFor(next.type).includes(next.category)) next.category = undefined
  return next
}

const COLOURS: Record<string, string> = {
  Food: '#B4533B', Transport: '#183B32', Travel: '#3C6E91', Rent: '#7A4E7E', Utilities: '#C3A16B',
  Shopping: '#C77B4A', Entertainment: '#8C3F5D', Health: '#20805A', Education: '#5C6BB0', Other: '#8A8F98',
}

export const categoryColour = (category: string) => COLOURS[category] ?? '#8A8F98'
