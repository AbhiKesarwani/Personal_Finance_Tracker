import { QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  createTransaction, deleteTransaction, getHealth, getSummary, listTransactions,
  reclassifyTransaction, type TransactionFilters,
} from '../api/client'
import { parseError } from '../api/errors'

const POLL_MS = 5000

export const keys = {
  transactions: ['transactions'] as const,
  list: (filters: TransactionFilters) => ['transactions', filters] as const,
  summary: ['summary'] as const,
  health: ['health'] as const,
}

export const createQueryClient = () => new QueryClient({
  defaultOptions: {
    queries: {
      // One retry for connection and server faults; a 4xx answer will not change.
      retry: (count, error) => count < 1 && (parseError(error).status ?? 500) >= 500,
      refetchInterval: POLL_MS,
      refetchIntervalInBackground: false, // no polling while the tab is hidden
    },
    mutations: { retry: false },
  },
})

export const useSummary = () => useQuery({ queryKey: keys.summary, queryFn: getSummary })

export const useTransactions = (filters: TransactionFilters, enabled: boolean) =>
  useQuery({ queryKey: keys.list(filters), queryFn: () => listTransactions(filters), enabled })

export const useHealth = () => useQuery({ queryKey: keys.health, queryFn: getHealth, retry: false })

/** Refetch after every write, failed ones too: a 404 or timeout also means the view may be stale. */
function useWrite<Input, Output>(mutationFn: (input: Input) => Promise<Output>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn,
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.transactions })
      void client.invalidateQueries({ queryKey: keys.summary })
    },
  })
}

export const useCreateTransaction = () => useWrite(createTransaction)
export const useReclassify = () =>
  useWrite((input: { id: number; category: string }) =>
    reclassifyTransaction(input.id, { category: input.category }))
export const useDeleteTransaction = () => useWrite(deleteTransaction)
