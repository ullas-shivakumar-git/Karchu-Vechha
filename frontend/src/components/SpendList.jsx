import { useState } from 'react'
import { ICONS, money } from '../utils/entries'
import { groupSpends, inMonth, monthsIn, showMonth, totalOf } from '../utils/groups'
import SpendRow from './SpendRow'

const count = (number) => `${number} ${number === 1 ? 'spend' : 'spends'}`
const sum = (total) => (total ? money(total) : '₹0')

export default function SpendList({ entries, status, locked, onAdd, onOpen, onSummary }) {
  const [month, setMonth] = useState('') // '' is every month
  const [by, setBy] = useState('time')

  const saved = entries.filter((entry) => entry.confirmed) // nothing counts until it is confirmed
  const waiting = entries.filter((entry) => !entry.confirmed)
  const months = monthsIn(saved)
  const picked = months.includes(month) ? month : '' // the last spend of a month can be deleted
  const shown = inMonth(saved, picked)
  const total = totalOf(shown)
  const kind = by === 'category' ? 'category' : picked ? 'day' : 'month'
  const groups = groupSpends(shown, kind)
  const most = Math.max(...groups.map((group) => group.total), 1)

  const card = (entry) => (
    <li key={entry.id}>
      <SpendRow spend={entry} disabled={locked} onClick={() => onOpen(entry)} />
      {entry.summary && <p>{entry.summary}</p>}
      {status[entry.id] && <p className="soft" role="status">{status[entry.id]}</p>}
      {entry.confirmed && !entry.summary && status[entry.id] !== 'Writing a summary...' && (
        <button className="link" onClick={() => onSummary(entry)}>Get summary</button>
      )}
    </li>
  )

  return (
    <section className="entries">
      <h2>Your spends</h2>
      {entries.length === 0 && <p className="soft">Nothing here yet. Tap the mic and say what you bought.</p>}

      {waiting.length > 0 && (
        <div className="group">
          <p className="group-title"><strong>Not checked yet</strong></p>
          <ul className="group-rows">{waiting.map(card)}</ul>
        </div>
      )}

      {saved.length > 0 && (
        <>
          <div className="chips" role="group" aria-label="Month">
            {['', ...months].map((one) => (
              <button key={one} className="chip" aria-pressed={one === picked} onClick={() => setMonth(one)}>
                {one ? showMonth(one) : 'All'}
              </button>
            ))}
          </div>

          <div className="total">
            <span className="soft">{picked ? `Spent in ${showMonth(picked)}` : 'Spent in all months'}</span>
            <strong className="price">{sum(total)}</strong>
            <span className="soft">{count(shown.length)}</span>
          </div>

          <div className="tabs tabs-wide" role="group" aria-label="Group by">
            <button aria-pressed={by === 'time'} onClick={() => setBy('time')}>By time</button>
            <button aria-pressed={by === 'category'} onClick={() => setBy('category')}>By category</button>
          </div>

          {groups.map((group) => (
            <details key={`${kind} ${picked} ${group.key}`} className="group">
              <summary className="group-title">
                {kind === 'category' && <span className="icon" aria-hidden="true">{ICONS[group.key] ?? ICONS.Other}</span>}
                <span className="row-text">
                  <strong>{group.name}</strong>
                  <small>
                    {count(group.entries.length)}
                    {kind === 'category' && total > 0 && ` · ${Math.round((group.total / total) * 100)}%`}
                  </small>
                </span>
                <strong>{sum(group.total)}</strong>
                <span className="group-bar" aria-hidden="true"><span style={{ width: `${(group.total / most) * 100}%` }} /></span>
              </summary>
              <ul className="group-rows">{group.entries.map(card)}</ul>
            </details>
          ))}
        </>
      )}
      <button className="button button-wide" disabled={locked} onClick={onAdd}>Add by hand</button>
    </section>
  )
}
