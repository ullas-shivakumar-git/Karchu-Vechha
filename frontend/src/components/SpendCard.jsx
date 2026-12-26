import { useState } from 'react'
import { getSummary } from '../services/api'
import { CATEGORIES, RUPEE, updateEntry } from '../utils/entries'

const FIELDS = [
  { name: 'item', label: 'Item', type: 'text' },
  { name: 'brand', label: 'Brand', type: 'text' },
  { name: 'quantity', label: 'Quantity', type: 'number' },
  { name: 'unit', label: 'Unit', type: 'text' },
  { name: 'per_unit_cost', label: `Price for one (${RUPEE})`, type: 'number' },
  { name: 'amount', label: `Total (${RUPEE})`, type: 'number' },
  { name: 'category', label: 'Category', type: 'select' },
  { name: 'date_posted', label: 'Date', type: 'date' },
  { name: 'description', label: 'Description', type: 'text' },
  { name: 'price_note', label: 'Price Note', type: 'text' },
]

export default function SpendCard({ entry, onChange, onSummary, onRemove }) {
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const ready = entry.item?.trim() && Number(entry.amount) > 0

  async function confirmSpend() {
    const saved = { ...entry, confirmed: true, summary: '' }
    onChange(saved)
    setOpen(false)
    setError('')
    setLoading(true)
    try {
      const data = await getSummary(saved)
      onSummary(saved, data.summary)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  if (entry.confirmed && !open) {
    return (
      <li className="card card-saved">
        <button className="summary" onClick={() => setOpen(true)}>
          <span>
            <strong>{entry.item}</strong>
            <small>{[entry.category, entry.date_posted].filter(Boolean).join(' · ')}</small>
          </span>
          <strong>{RUPEE}{entry.amount}</strong>
        </button>
        {entry.summary && <p className="summary-text">{entry.summary}</p>}
        {loading && <p className="summary-text hint">Writing a summary...</p>}
        {error && <p className="summary-text error" role="alert">{error}</p>}
        {!entry.summary && !loading && (
          <button className="button summary-text" onClick={confirmSpend}>Get summary</button>
        )}
      </li>
    )
  }

  return (
    <li className={entry.confirmed ? 'card card-saved' : 'card'}>
      {FIELDS.map((field) => {
        const input = {
          value: entry[field.name] ?? '',
          onChange: (e) => onChange(updateEntry(entry, field.name, e.target.value)),
        }
        return (
          <label key={field.name} className={`field field-${field.name}`}>
            {field.label}{' '}
            {field.type === 'select' ? (
              <select {...input}>
                {!entry[field.name] && <option value="">Choose</option>}
                {CATEGORIES.map((name) => <option key={name}>{name}</option>)}
              </select>
            ) : (
              <input type={field.type} min={field.type === 'number' ? '0' : undefined} step="any" {...input} />
            )}
          </label>
        )
      })}
      <div className="card-actions">
        {entry.confirmed ? (
          <button className="button button-main" onClick={() => setOpen(false)}>Close</button>
        ) : (
          <button className="button button-main" disabled={!ready} onClick={confirmSpend}>Correct</button>
        )}
        <button className="button" onClick={onRemove}>Remove</button>
      </div>
    </li>
  )
}
