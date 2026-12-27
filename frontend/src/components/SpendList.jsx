import SpendRow from './SpendRow'

export default function SpendList({ entries, status, locked, onAdd, onOpen, onSummary }) {
  const newestFirst = [...entries].reverse()
  return (
    <section className="entries">
      <h2>Your spends</h2>
      {entries.length === 0 && <p className="soft">Nothing here yet. Tap the mic and say what you bought.</p>}
      <ul>
        {newestFirst.map((entry) => (
          <li key={entry.id} className="card">
            <SpendRow spend={entry} disabled={locked} onClick={() => onOpen(entry)} />
            {entry.summary && <p>{entry.summary}</p>}
            {status[entry.id] && <p className="soft" role="status">{status[entry.id]}</p>}
            {entry.confirmed && !entry.summary && status[entry.id] !== 'Writing a summary...' && (
              <button className="link" onClick={() => onSummary(entry)}>Get summary</button>
            )}
          </li>
        ))}
      </ul>
      <button className="button button-wide" disabled={locked} onClick={onAdd}>Add by hand</button>
    </section>
  )
}
