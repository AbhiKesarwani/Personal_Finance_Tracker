// Mirrors the schemas in ../../openapi.json. Money is always a decimal string.
export type TransactionType = 'income' | 'expense'

export interface Transaction {
  id: number
  description: string
  amount: string
  transaction_type: TransactionType
  category: string
  auto_tagged: boolean
  timestamp: string | null
}

export interface TransactionCreateRequest {
  description: string
  amount: string
  transaction_type: TransactionType
}

export interface ReclassifyRequest {
  category: string
}

export interface CategoryTotal {
  category: string
  transaction_type: TransactionType
  total: string
  count: number
}

export interface MonthSummary {
  month: string
  total_income: string
  total_expenses: string
  net_balance: string
  categories: CategoryTotal[]
}

export interface MonthlySummaryResponse {
  months: MonthSummary[]
}

export interface ErrorResponse {
  code: string
  message: string
  details: Record<string, unknown>
}

export interface HealthResponse {
  status: 'ok'
}
