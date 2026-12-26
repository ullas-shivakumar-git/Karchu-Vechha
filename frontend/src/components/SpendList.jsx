import SpendCard from "./SpendCard"

export default function SpendList({entries, onAdd, onChange, onSummary, onRemove}) {
    return (
        <section className="entries">
            <h2>Your Spends</h2>
            {entries.length === 0 && <p className="hint">Nothing here yet. Record something, or add it by hand.</p>}
            <ul>
                {entries.map((entry) => (
                <SpendCard
                    key = {entry.id}
                    entry = {entry}
                    onChange= {onChange}
                    onSummary= {onSummary}
                    onRemove= { () => onRemove(entry.id)} 
                />))}
            </ul>
            <button className="button button-wide" onClick={() => onAdd([{}])}>Add by Hand</button>
        </section>
    )
}