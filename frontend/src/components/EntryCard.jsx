import { RUPEE, updateEntry } from '../utils/entries' 

const FIELDS = [
  { name: 'item', label: 'Item', type: 'text' },
  { name: 'brand', label: 'Brand', type: 'text' },
  { name: 'quantity', label: 'Quantity', type: 'number' },
  { name: 'unit', label: 'Unit', type: 'text' },
  { name: 'per_unit_cost', label: `Price for one (${RUPEE})`, type: 'number' },
  { name: 'amount', label: `Total (${RUPEE})`, type: 'number' },
  { name: 'price_note', label: 'Price Note', type: 'text'}
]

export default function EntryCard({entry,onChange,onRemove}) {
    const ready = entry.item?.trim() && Number(entry.amount) > 0

    return (
        <li className={entry.confirmed ? 'card card-saved' : 'card'}>
            {FIELDS.map((field) => (
                <label key = {field.name} className={`field field-${field.name}`}>{field.label}{' '}
                <input
                    type = {field.type}
                    min = "0"
                    step = "any"
                    value = {entry[field.name] ?? ''}
                    onChange = {(e) => onChange(updateEntry(entry,field.name,e.target.value))}
                />
                </label>
            ))}
            <div className="card-actions">
            <button 
                className="button button-main"
                disabled={!ready || entry.confirmed}
                onClick={() => onChange({ ...entry, confirmed: true})}
            >
                {entry.confirmed ? 'Saved ✓' : 'Correct'}
            </button>
            <button className="button" onClick={onRemove}>Remove</button>
            </div>
        </li>
    )
}

