import { showDay } from './entries.js'

const LONG_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

// '2026-12' becomes December, and the year only if it is not this year
export function showMonth(month) {
  if (!month) return 'No date'
  const [year, number] = month.split('-').map(Number)
  return LONG_MONTHS[number - 1] + (year === new Date().getFullYear() ? '' : ` ${year}`)
}

const monthOf = (entry) => (entry.date_posted ?? '').slice(0, 7)

// Whole paise, so that many small amounts add up exactly
const paise = (entry) => Math.round(Number(entry.amount || 0) * 100)
export const totalOf = (entries) => entries.reduce((sum, entry) => sum + paise(entry), 0) / 100

// The months that have a spend, newest first
export function monthsIn(entries) {
  return [...new Set(entries.map(monthOf))].filter(Boolean).sort().reverse()
}

export const inMonth = (entries, month) => (month ? entries.filter((entry) => monthOf(entry) === month) : entries)

// by is 'day', 'month' or 'category'. Time goes from new to old, and categories from most to least money.
export function groupSpends(entries, by) {
  const keyOf = { day: (one) => one.date_posted ?? '', month: monthOf, category: (one) => one.category || 'Other' }[by]
  const nameOf = { day: (key) => showDay(key) || 'No date', month: showMonth, category: (key) => key }[by]
  const groups = new Map()
  for (const entry of entries) {
    const key = keyOf(entry)
    groups.set(key, [...(groups.get(key) ?? []), entry])
  }
  const newestFirst = (a, b) => (b.date_posted ?? '').localeCompare(a.date_posted ?? '')
  const all = [...groups].map(([key, some]) => ({ key, name: nameOf(key), total: totalOf(some), entries: some.toReversed().sort(newestFirst) }))
  return all.sort(by === 'category' ? (a, b) => b.total - a.total : (a, b) => b.key.localeCompare(a.key))
}
