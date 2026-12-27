export const RUPEE = '₹'

export const CATEGORIES = [
  'Groceries', 'Eating out', 'Transport', 'Bills', 'Health',
  'Shopping', 'Entertainment', 'Education', 'Other',
]

export const ICONS = {
  Groceries: '🛒', 'Eating out': '🍽️', Transport: '🚌', Bills: '💡', Health: '💊',
  Shopping: '🛍️', Entertainment: '🎬', Education: '📚', Other: '🧾',
}

export const FIELDS = [
  { name: 'item', label: 'Item', type: 'text' },
  { name: 'brand', label: 'Brand', type: 'text' },
  { name: 'quantity', label: 'Quantity', type: 'number' },
  { name: 'unit', label: 'Unit', type: 'text' },
  { name: 'per_unit_cost', label: `Price for one (${RUPEE})`, type: 'number' },
  { name: 'amount', label: `Total (${RUPEE})`, type: 'number' },
  { name: 'category', label: 'Category', type: 'select' },
  { name: 'date_posted', label: 'Date', type: 'date' },
  { name: 'description', label: 'Description', type: 'text' },
  { name: 'price_note', label: 'Price note', type: 'text' },
]

function toDay(date) {
  return date.toLocaleDateString('en-CA') // gives YYYY-MM-DD
}

export function showDay(day) {
  if (!day) return ''
  const yesterday = new Date()
  yesterday.setDate(yesterday.getDate() - 1)
  if (day === toDay(new Date())) return 'Today'
  if (day === toDay(yesterday)) return 'Yesterday'
  return new Date(`${day}T00:00`).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
}

export function money(amount) {
  return amount ? RUPEE + Number(amount).toLocaleString('en-IN', { maximumFractionDigits: 2 }) : `${RUPEE}?`
}

export function updateEntry(entry, field, value) {
  const changed = { ...entry, [field]: value, confirmed: false, summary: '' }
  const quantity = Number(changed.quantity)

  if (field === 'amount') {
    changed.per_unit_cost = quantity > 0 && value ? (Number(value) / quantity).toFixed(2) : ''
  } else if ((field === 'quantity' || field === 'per_unit_cost') && quantity > 0 && changed.per_unit_cost) {
    changed.amount = (quantity * Number(changed.per_unit_cost)).toFixed(2)
  }
  return changed
}

export function newEntry(found = {}) {
  return {
    ...found,
    category: found.category ?? 'Other',
    date_posted: found.date_posted ?? toDay(new Date()),
    id: crypto.randomUUID(),
    confirmed: false,
  }
}

// The fields we must ask for before a spend can be saved
export function missingFields(entry) {
  const missing = []
  if (!entry.item?.trim()) missing.push('item')
  if (!(Number(entry.amount) > 0)) missing.push('amount')
  return missing
}

function sameValue(field, a, b) {
  if (field.type === 'number' && a && b) return Number(a) === Number(b)
  return (a ?? '') === (b ?? '')
}

export function changedFields(before, after) {
  return FIELDS.filter((field) => !sameValue(field, before[field.name], after[field.name]))
}

// Prices go last, so a price the person said is never recalculated
const FIX_ORDER = [
  'item', 'brand', 'unit', 'category', 'date_posted', 'description',
  'quantity', 'per_unit_cost', 'amount',
]

// Add in whole paise, so that 0.1 + 0.2 does not become 0.30000000000000004
function addTo(value, more) {
  return Math.max(0, (Math.round(Number(value || 0) * 100) + Math.round(Number(more) * 100)) / 100)
}

export function applyFix(entry, changes) {
  let fixed = entry
  if (changes.add_quantity) changes = { ...changes, quantity: addTo(entry.quantity, changes.add_quantity) }
  if (changes.add_amount) changes = { ...changes, amount: addTo(entry.amount, changes.add_amount) }
  for (const field of FIX_ORDER) {
    if (changes[field] != null) fixed = updateEntry(fixed, field, changes[field])
  }
  return fixed
}
