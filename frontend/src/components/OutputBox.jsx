export default function OutputBox({ text, onClear }) {
  return (
    <div className="heard">
      <p>
        <span className="heard-label">You said</span>
        <span className="heard-text">{text}</span>
      </p>
      <button className="button" onClick={onClear}>Clear</button>
    </div>
  )
}
