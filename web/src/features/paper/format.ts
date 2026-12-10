/** Rupees and signed ratios for the Paper pages. Null stays an en dash, matching `lib/format`. */

const DASH = '–'
const INR = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const COUNT = new Intl.NumberFormat('en-IN')

/** ₹10,000, with Indian digit grouping. A leading hyphen from Intl becomes a minus sign. */
export function formatInr(n: number): string {
  return INR.format(n).replace('-', '−')
}

/** +₹200 / −₹200 / ₹0. The sign is outside the currency symbol so a loss is obvious in a column. */
export function formatSignedInr(n: number): string {
  const body = formatInr(Math.abs(n)).replace('−', '')
  if (n > 0) return `+${body}`
  if (n < 0) return `−${body}`
  return body
}

export function formatCount(n: number): string {
  return COUNT.format(n)
}

/** 0.153 → "+15.3%". `null` is not passed here; callers render the dash. */
export function formatSignedRatio(n: number, digits = 1): string {
  const rounded = Number(Math.abs(n * 100).toFixed(digits))
  const body = `${rounded.toFixed(digits)}%`
  if (n > 0 && rounded !== 0) return `+${body}`
  if (n < 0 && rounded !== 0) return `−${body}`
  return body
}

export function formatPrice(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return DASH
  return n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

/** CLV = Price / Closing Price − 1. Missing Closing Price (in-play bets) is null. */
export function closingLineValue(price: number, closing: number | null): number | null {
  if (closing === null || closing === 0 || Number.isNaN(closing)) return null
  return price / closing - 1
}

export { DASH }
