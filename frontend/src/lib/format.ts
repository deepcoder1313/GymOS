import { format, formatDistanceToNow, parseISO } from 'date-fns'

export function moneyToNumber(value: string | number) {
  const amount = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(amount) ? amount : 0
}

export function formatMoney(value: string | number) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(moneyToNumber(value))
}

function parseDate(value: string) {
  const date = parseISO(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatDate(value: string | null | undefined) {
  if (!value) return '—'
  const date = parseDate(value)
  return date ? format(date, 'dd MMM yyyy') : '—'
}

export function formatDateTime(value: string | null | undefined) {
  if (!value) return '—'
  const date = parseDate(value)
  return date ? format(date, 'dd MMM yyyy, HH:mm') : '—'
}

export function formatTime(value: string | null | undefined) {
  if (!value) return '—'
  const date = parseDate(value)
  return date ? format(date, 'HH:mm') : '—'
}

export function formatRelative(value: string | null | undefined) {
  if (!value) return '—'
  const date = parseDate(value)
  return date ? formatDistanceToNow(date, { addSuffix: true }) : '—'
}

export function toDateInput(value: string | null | undefined) {
  if (!value) return ''
  const date = parseDate(value)
  return date ? format(date, 'yyyy-MM-dd') : value.slice(0, 10)
}

export function dateInputToIso(value: string) {
  if (!value) return null
  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return null
  return date.toISOString()
}

export function startOfDayIso(value: string) {
  return new Date(`${value}T00:00:00`).toISOString()
}

export function endOfDayIso(value: string) {
  return new Date(`${value}T23:59:59`).toISOString()
}

export function todayInputValue() {
  return format(new Date(), 'yyyy-MM-dd')
}

export function monthStartInputValue() {
  return format(new Date(), 'yyyy-MM-01')
}

export function isWithinDateInputs(value: string, from: string, to: string) {
  const date = parseISO(value)
  if (Number.isNaN(date.getTime())) return false
  if (from && date < new Date(`${from}T00:00:00`)) return false
  if (to && date > new Date(`${to}T23:59:59`)) return false
  return true
}
