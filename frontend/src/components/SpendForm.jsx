import { CATEGORIES, FIELDS, updateEntry } from '../utils/entries'

export default function SpendForm({ entry, onChange }) {
  return (
    <div className="form">
      {FIELDS.map(({ name, label, type }) => {
        const input = {
          value: entry[name] ?? '',
          onChange: (e) => onChange(updateEntry(entry, name, e.target.value)),
        }
        return (
          <label key={name} className={`field field-${name}`}>
            {label}
            {type === 'select' ? (
              <select {...input}>
                {CATEGORIES.map((one) => <option key={one}>{one}</option>)}
              </select>
            ) : (
              <input type={type} min={type === 'number' ? '0' : undefined} step="any" {...input} />
            )}
          </label>
        )
      })}
    </div>
  )
}
