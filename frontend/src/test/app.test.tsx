import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { beforeEach, describe, expect, it } from 'vitest'
import { App } from '../App'
import { http } from '../api/client'
import { createQueryClient } from '../hooks/queries'
import type { Transaction } from '../types/api'

// A fake API at the HTTP boundary, used only by these tests.
let rows: Transaction[]
let writes: string[]
let failWith: { status: number; code: string; message: string } | null

const summary = () => ({
  months: rows.length === 0 ? [] : [{
    month: '2026-11', total_income: '0.00', total_expenses: rows[0].amount, net_balance: `-${rows[0].amount}`,
    categories: [{ category: rows[0].category, transaction_type: 'expense', total: rows[0].amount, count: 1 }],
  }],
})

async function fakeApi(config: InternalAxiosRequestConfig) {
  const reply = (data: unknown, status = 200) => ({ data, status, statusText: '', headers: {}, config })
  const method = config.method!.toUpperCase()
  const url = config.url!
  if (method === 'GET') {
    if (url === '/health') return reply({ status: 'ok' })
    return reply(url === '/transactions/summary' ? summary() : rows)
  }
  const body = config.data ? JSON.parse(config.data as string) : undefined
  writes.push(`${method} ${url} ${config.data ?? ''}`.trim())
  if (failWith) {
    throw new AxiosError('failed', 'ERR_BAD_REQUEST', config, {},
      reply({ ...failWith, details: failWith.status === 409 ? { existing_id: 1, window_seconds: 90 } : {} }, failWith.status))
  }
  if (method === 'POST') {
    rows = [{ id: 2, ...body, category: 'Transport', auto_tagged: true, timestamp: '2026-11-05T10:00:00Z' }]
    return reply(rows[0], 201)
  }
  if (method === 'PATCH') {
    rows = [{ ...rows[0], category: body.category, auto_tagged: false }]
    return reply(rows[0])
  }
  rows = []
  return reply('', 204)
}

beforeEach(() => {
  rows = [{ id: 1, description: 'Lunch', amount: '120.00', transaction_type: 'expense', category: 'Food',
    auto_tagged: true, timestamp: '2026-11-02T08:30:00Z' }]
  writes = []
  failWith = null
  http.defaults.adapter = fakeApi
})

async function open() {
  render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>)
  await screen.findByRole('rowheader', { name: 'Lunch' })
  return userEvent.setup()
}

const card = (name: string) => screen.getByRole('region', { name })

async function fillExpense(user: ReturnType<typeof userEvent.setup>, description: string, amount: string) {
  await user.click(screen.getByRole('button', { name: '+ Add transaction' }))
  await user.type(screen.getByLabelText('Description'), description)
  await user.type(screen.getByLabelText('Amount (₹)'), amount)
  await user.click(screen.getByRole('button', { name: 'Save transaction' }))
}

describe('dashboard', () => {
  it('opens on the latest month with data', async () => {
    await open()
    expect(screen.getByRole('heading', { level: 2, name: 'November 2026' })).toBeTruthy()
    expect(within(card('Net balance')).getByText('-₹120.00')).toBeTruthy()
  })

  it('creates a transaction with a string amount and refreshes the summary', async () => {
    const user = await open()
    await fillExpense(user, '  Uber ride ', '350.25')
    expect(await screen.findByText(/Category: Transport \(automatic\)/)).toBeTruthy()
    expect(writes).toEqual(['POST /transactions/ {"description":"Uber ride","amount":"350.25","transaction_type":"expense"}'])
    await waitFor(() => expect(within(card('Total expenses')).getByText('₹350.25')).toBeTruthy())
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('does not send invalid input', async () => {
    const user = await open()
    await fillExpense(user, ' ', '12.345')
    expect(screen.getByText('Enter a description.')).toBeTruthy()
    expect(screen.getByText(/up to two decimals/)).toBeTruthy()
    expect(writes).toEqual([])
  })

  it('shows a duplicate rejection, keeps the input and does not resend', async () => {
    failWith = { status: 409, code: 'DUPLICATE_TRANSACTION', message: 'A matching transaction already exists' }
    const user = await open()
    await fillExpense(user, 'Lunch', '120.00')
    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toBe('Duplicate transaction not saved'
      + 'An identical transaction was recorded within the last 90 seconds. No second copy was created.')
    expect((screen.getByLabelText('Description') as HTMLInputElement).value).toBe('Lunch')
    expect(writes).toHaveLength(1)
  })

  it('reclassifies with only compatible categories and shows Manual', async () => {
    const user = await open()
    await user.click(screen.getByRole('button', { name: 'Reclassify Lunch' }))
    const select = screen.getByLabelText('New category')
    expect(within(select).queryByRole('option', { name: 'Salary' })).toBeNull()
    await user.selectOptions(select, 'Travel')
    await user.click(screen.getByRole('button', { name: 'Save category' }))
    expect(await screen.findByText('Manual')).toBeTruthy()
    expect(writes).toEqual(['PATCH /transactions/1/reclassify {"category":"Travel"}'])
    await waitFor(() => expect(screen.getAllByText('Travel').length).toBeGreaterThan(1))
  })

  it('deletes only after confirmation and refreshes totals', async () => {
    const user = await open()
    await user.click(screen.getByRole('button', { name: 'Delete Lunch' }))
    const dialog = screen.getByRole('dialog')
    expect(dialog.textContent).toContain('Lunch — ₹120.00')
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(writes).toEqual([])

    await user.click(screen.getByRole('button', { name: 'Delete Lunch' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }))
    // both the list and the category summary
    await waitFor(() => expect(screen.getAllByText('No transactions in November 2026.')).toHaveLength(2))
    expect(writes).toEqual(['DELETE /transactions/1'])
    await waitFor(() => expect(within(card('Total expenses')).getByText('₹0.00')).toBeTruthy())
  })

  it('keeps the transaction when deletion fails', async () => {
    failWith = { status: 503, code: 'DATABASE_BUSY', message: 'The database is busy; please retry' }
    const user = await open()
    await user.click(screen.getByRole('button', { name: 'Delete Lunch' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Nothing was changed')
    expect(rows).toHaveLength(1)
    expect(writes).toHaveLength(1)
  })

  it('resets filters', async () => {
    const user = await open()
    const type = screen.getByLabelText('Type', { selector: 'select' }) as HTMLSelectElement
    await user.selectOptions(type, 'income')
    await user.click(screen.getByRole('button', { name: 'Reset filters' }))
    expect(type.value).toBe('')
  })

  it('shows dashes, not zeros, when the API cannot be reached', async () => {
    http.defaults.adapter = async (config) => { throw new AxiosError('x', 'ERR_NETWORK', config) }
    render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>)
    expect(await screen.findByText('Backend unreachable', {}, { timeout: 4000 })).toBeTruthy()
    expect((await screen.findByText('Summary could not be loaded', {}, { timeout: 4000 }))).toBeTruthy()
    expect(within(card('Total income')).getByText('—')).toBeTruthy()
  })
})
