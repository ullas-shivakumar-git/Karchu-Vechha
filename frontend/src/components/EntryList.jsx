import EntryCard from "./EntryCard"

export default function EntryList({entries, onAdd, onChange, onRemove}) {
    return (
        <section className="entries">
            <h2>Your Spends</h2>
            {entries.length === 0 && <p className="hint">Nothing here yet. Record something, or add it by hand.</p>}
            <ul>
                {entries.map((entry) => (
                <EntryCard
                    key = {entry.id}
                    entry = {entry}
                    onChange= {onChange}
                    onRemove= { () => onRemove(entry.id)} 
                />))}
            </ul>
            <button className="button button-wide" onClick={() => onAdd([{}])}>Add by Hand</button>
        </section>
    )
}