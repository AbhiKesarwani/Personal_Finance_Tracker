// Display and validation work on the API's decimal strings; no floating point is involved.

/** "-1234567.50" -> "-₹12,34,567.50" (Indian grouping). */
export function formatINR(value: string): string {
  const match = /^(-?)(\d+)\.(\d{2})$/.exec(value)
  if (!match) return value
  const [, sign, whole, paise] = match
  const head = whole.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',')
  const grouped = head ? `${head},${whole.slice(-3)}` : whole
  return `${sign}₹${grouped}.${paise}`
}

/** Short axis label such as "₹35K" or "₹1.4L". Approximate: for chart ticks only. */
export function compactINR(value: number): string {
  const [size, suffix] = value >= 1e7 ? [1e7, 'Cr'] : value >= 1e5 ? [1e5, 'L'] : value >= 1e3 ? [1e3, 'K'] : [1, '']
  return `₹${Number((value / size).toFixed(1))}${suffix}`
}

export const toPaise = (value: string): bigint => BigInt(value.replace('.', ''))

/** Share of part in total as a percentage with one decimal; "0.0" when total is zero. */
export function percentOf(part: string, total: string): string {
  const whole = toPaise(total)
  if (whole === 0n) return '0.0'
  const tenths = (toPaise(part) * 1000n + whole / 2n) / whole
  return `${tenths / 10n}.${tenths % 10n}`
}

/** The server's rule: positive, at most 999999999.99, at most two decimals. */
export function amountError(input: string): string | null {
  const value = input.trim()
  if (!value) return 'Enter an amount.'
  if (value.startsWith('-')) return 'Amount must be positive.'
  if (!/^(0|[1-9]\d*)(\.\d{1,2})?$/.test(value)) {
    return 'Use digits with up to two decimals, for example 350.25 (no commas or symbols).'
  }
  if (value.split('.')[0].length > 9) return 'Amount cannot exceed 999999999.99.'
  if (!/[1-9]/.test(value)) return 'Amount must be greater than zero.'
  return null
}
