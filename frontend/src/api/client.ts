import axios from 'axios'
import type {
  HealthResponse, MonthlySummaryResponse, ReclassifyRequest, Transaction,
  TransactionCreateRequest, TransactionType,
} from '../types/api'

export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')

export const http = axios.create({ baseURL: API_BASE_URL, timeout: 10_000 })

export interface TransactionFilters {
  month?: string
  transaction_type?: TransactionType
  category?: string
}

export const listTransactions = (filters: TransactionFilters) =>
  http.get<Transaction[]>('/transactions/', { params: filters }).then((r) => r.data)

export const getSummary = () =>
  http.get<MonthlySummaryResponse>('/transactions/summary').then((r) => r.data)

export const getHealth = () => http.get<HealthResponse>('/health').then((r) => r.data)

export const createTransaction = (body: TransactionCreateRequest) =>
  http.post<Transaction>('/transactions/', body).then((r) => r.data)

export const reclassifyTransaction = (id: number, body: ReclassifyRequest) =>
  http.patch<Transaction>(`/transactions/${id}/reclassify`, body).then((r) => r.data)

export const deleteTransaction = (id: number) =>
  http.delete(`/transactions/${id}`).then(() => undefined) // 204, no body
