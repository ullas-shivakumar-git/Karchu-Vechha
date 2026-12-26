export const RUPEE = '₹'

export function updateEntry(entry, field, value) {
  const changed = { ...entry, [field]: value, confirmed: false }
  const quantity = Number(changed.quantity)

  if (field === 'amount') {
    changed.per_unit_cost = quantity > 0 && value ? (Number(value) / quantity).toFixed(2) : ''
  } else if ((field === 'quantity' || field === 'per_unit_cost') && quantity > 0 && changed.per_unit_cost) {
    changed.amount = (quantity * Number(changed.per_unit_cost)).toFixed(2)
  }
  return changed
}

export function newEntry(found = {}) {
  return { ...found, id: crypto.randomUUID(), confirmed: false }
}