import { useEffect, useRef, useState } from 'react'
import { applyFix, changedFields, ICONS, missingFields, money, showDay, updateEntry } from '../utils/entries'
import SpendForm from './SpendForm'
import SpendRow from './SpendRow'

const QUESTIONS = { item: 'What did you buy?', amount: 'How much was it? (₹)' }
const HIDDEN = ['amount', 'per_unit_cost'] // the big price already shows these

const written = (name, value) => (name === 'date_posted' ? showDay(value) : value) || 'empty'

function Details({ spend, before, asking, onChange }) {
  const changes = before ? changedFields(before, spend) : []
  const priceChanged = changes.some((field) => field.name === 'amount')
  const size = [spend.quantity, spend.unit].filter(Boolean).join(' ')

  return (
    <>
      <span className="icon icon-big" aria-hidden="true">{ICONS[spend.category] ?? ICONS.Other}</span>
      {!asking.includes('item') && <strong className="name">{spend.item}</strong>}
      {priceChanged && <s className="old-price">{money(before.amount)}</s>}
      {!asking.includes('amount') && <span className="price">{money(spend.amount)}</span>}
      <span className="soft">
        {[size, spend.brand, showDay(spend.date_posted), spend.category].filter(Boolean).join(' · ')}
      </span>
      {spend.price_note && <span className="soft">You said: {spend.price_note}</span>}
      {changes.filter((field) => !HIDDEN.includes(field.name)).map(({ name, label }) => (
        <span key={name} className="change">
          {label}: <s>{written(name, before[name])}</s> → <strong>{written(name, spend[name])}</strong>
        </span>
      ))}
      {asking.map((name) => (
        <label key={name} className="field ask">
          {QUESTIONS[name]}
          <input
            type={name === 'amount' ? 'number' : 'text'}
            min={name === 'amount' ? '0' : undefined}
            step="any"
            value={spend[name] ?? ''}
            onChange={(e) => onChange(updateEntry(spend, name, e.target.value))}
          />
        </label>
      ))}
    </>
  )
}

function Card({ step, entries, count, onSave, onDelete, onSkip }) {
  const matches = step.entry ? [] : entries.filter((entry) => step.ids.includes(entry.id))
  const [chosenId, setChosenId] = useState(step.ids?.length === 1 && !step.new_entry ? step.ids[0] : null)
  const [asNew, setAsNew] = useState(false) // none of the choices, but a new spend
  const [edited, setEdited] = useState(null)
  const [editing, setEditing] = useState(Boolean(step.edit))
  const titleRef = useRef(null)

  // Move the keyboard and screen reader to each new card
  useEffect(() => titleRef.current?.focus(), [])

  const before = matches.find((entry) => entry.id === chosenId)
  const start = step.entry ?? (asNew ? step.new_entry : null) ?? (before && applyFix(before, step.changes ?? {}))
  const spend = edited ?? start

  let title = 'New spend'
  if (matches.length === 0 && !step.entry && !asNew) title = 'That spend is no longer in your list'
  else if (!spend) title = step.question || `Which one do you want to ${step.delete ? 'delete' : 'change'}?`
  else if (step.delete) title = 'Delete this spend?'
  else if (before) title = 'Change this spend?'
  else if (step.missing) title = 'Not in your list. Add it as new?'

  function save() {
    // Nothing was changed, so there is nothing to save
    if (before?.confirmed && changedFields(before, spend).length === 0) onSkip(spend, before)
    else onSave(spend, before)
  }

  return (
    <>
      <div className={`stack stack-${Math.min(count, 3)}`}>
        <div className="big-card">
          <h2 ref={titleRef} tabIndex={-1}>{title}</h2>
          {!spend && matches.map((entry) => (
            <SpendRow key={entry.id} spend={entry} onClick={() => setChosenId(entry.id)} />
          ))}
          {!spend && step.new_entry && (
            <button className="link" onClick={() => setAsNew(true)}>None of these. Add {step.new_entry.item} {money(step.new_entry.amount)} as new</button>
          )}
          {spend && editing && <SpendForm entry={spend} onChange={setEdited} />}
          {spend && !editing && (
            <Details
              spend={spend}
              before={before}
              asking={step.delete ? [] : missingFields(start)}
              onChange={setEdited}
            />
          )}
          {spend && !step.delete && !editing && (
            <button className="link" onClick={() => setEditing(true)}>Edit details</button>
          )}
          {before && step.edit && (
            <button className="link link-red" onClick={() => onDelete(before)}>Delete this spend</button>
          )}
        </div>
      </div>

      <div className="choices">
        <button className="choice" onClick={() => onSkip(spend, before)}>
          <span className="round" aria-hidden="true">✕</span>Skip
        </button>
        {spend && step.delete && (
          <button className="choice" onClick={() => onDelete(before)}>
            <span className="round round-red" aria-hidden="true">✓</span>Delete
          </button>
        )}
        {spend && !step.delete && (
          <button className="choice" disabled={missingFields(spend).length > 0} onClick={save}>
            <span className="round round-green" aria-hidden="true">✓</span>Save
          </button>
        )}
      </div>
    </>
  )
}

export default function CardStack({ steps, done, ...rest }) {
  return (
    <section className="review">
      <p className="soft">{done + 1} of {done + steps.length}</p>
      <Card key={steps[0].key} step={steps[0]} count={steps.length} {...rest} />
    </section>
  )
}
