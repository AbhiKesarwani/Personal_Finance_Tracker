import { AxiosError, AxiosHeaders } from 'axios'
import { describe, expect, it } from 'vitest'
import openapi from '../../../openapi.json'
import { parseError, writeErrorText } from '../api/errors'
import { ALL_CATEGORIES, CATEGORIES, changeFilters, DEFAULT_FILTERS } from '../utils/categories'
import { amountError, compactINR, formatINR, percentOf } from '../utils/money'
import { initialMonth, shiftMonth, emptyMonth } from '../utils/months'

describe('money', () => {
  it('accepts canonical amounts and rejects the rest', () => {
    for (const ok of ['0.01', '12.50', '12.5', '7', '999999999.99', ' 350.25 ']) expect(amountError(ok), ok).toBeNull()
    for (const bad of ['', '0', '0.00', '-1', '12.345', '1,000', '1e3', '.5', '05', '1000000000', 'NaN']) {
      expect(amountError(bad), bad).not.toBeNull()
    }
  })

  it('formats exact strings with Indian grouping', () => {
    expect(formatINR('0.01')).toBe('₹0.01')
    expect(formatINR('12.50')).toBe('₹12.50')
    expect(formatINR('999999999.99')).toBe('₹99,99,99,999.99')
    expect(formatINR('-1234567.05')).toBe('-₹12,34,567.05')
    // beyond Number's exact integer range
    expect(formatINR('90071992547409.93')).toBe('₹9,00,71,99,25,47,409.93')
  })

  it('shortens axis labels in lakh and crore', () => {
    expect([0, 35000, 140000, 25000000].map(compactINR)).toEqual(['₹0', '₹35K', '₹1.4L', '₹2.5Cr'])
  })

  it('computes shares without dividing by zero', () => {
    expect(percentOf('1.00', '3.00')).toBe('33.3')
    expect(percentOf('2.00', '3.00')).toBe('66.7')
    expect(percentOf('0.00', '0.00')).toBe('0.0')
  })
})

describe('categories and filters', () => {
  it('match the registry published in openapi.json', () => {
    const text = openapi.components.schemas.ReclassifyRequest.properties.category.description
    expect(text).toContain(`One of: ${ALL_CATEGORIES.join(', ')}.`)
    expect(text).toContain(`(expense: ${CATEGORIES.expense.join(', ')}; income: ${CATEGORIES.income.join(', ')})`)
  })

  it('drops a category the new type does not allow, and keeps Other', () => {
    const food = changeFilters(DEFAULT_FILTERS, { category: 'Food' })
    expect(changeFilters(food, { type: 'income' }).category).toBeUndefined()
    expect(changeFilters(food, { type: 'expense' }).category).toBe('Food')
    expect(changeFilters({ month: 'all', category: 'Other' }, { type: 'income' }).category).toBe('Other')
  })
})

describe('months', () => {
  const now = new Date('2027-03-31T23:30:00Z')
  it('opens on the latest month with data, else the current UTC month', () => {
    expect(initialMonth([emptyMonth('2026-10'), emptyMonth('2026-12'), emptyMonth('2026-11')], now)).toBe('2026-12')
    expect(initialMonth([], now)).toBe('2027-03')
  })
  it('steps across year boundaries', () => {
    expect(shiftMonth('2026-12', 1)).toBe('2027-01')
    expect(shiftMonth('2027-01', -1)).toBe('2026-12')
  })
})

describe('API errors', () => {
  const failure = (status: number, data: unknown) => {
    const config = { headers: new AxiosHeaders() }
    return new AxiosError('failed', 'ERR_BAD_REQUEST', config, {}, { status, data, statusText: '', headers: {}, config })
  }

  it('reads the standard error body', () => {
    const parsed = parseError(failure(422, {
      code: 'INVALID_AMOUNT', message: 'Request validation failed',
      details: { errors: [{ field: 'body.amount', message: 'too large' }] },
    }))
    expect(parsed).toMatchObject({ status: 422, code: 'INVALID_AMOUNT', details: ['amount: too large'] })
  })

  it('distinguishes no response, timeouts and non-JSON bodies', () => {
    expect(parseError(new AxiosError('x', 'ERR_NETWORK')).code).toBe('NETWORK_ERROR')
    expect(parseError(new AxiosError('x', 'ECONNABORTED')).code).toBe('TIMEOUT')
    expect(parseError(failure(500, '<html>trace</html>')).message).toBe('The API returned HTTP 500.')
    expect(writeErrorText(parseError(new AxiosError('x', 'ECONNABORTED')))).toContain('may or may not have been saved')
  })
})
