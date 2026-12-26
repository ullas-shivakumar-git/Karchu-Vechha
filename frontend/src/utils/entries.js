export const RUPEE = '₹'

export const CATEGORIES = [
  'Groceries', 'Eating out', 'Transport', 'Bills', 'Health',
  'Shopping', 'Entertainment', 'Education', 'Other',
]

function today() {
  return new Date().toLocaleDateString('en-CA') // gives YYYY-MM-DD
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
    date_posted: found.date_posted ?? today(),
    id: crypto.randomUUID(),
    confirmed: false,
  }
}