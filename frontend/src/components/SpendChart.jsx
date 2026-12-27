import { useState } from 'react'
import { money } from '../utils/entries'

// Nutrition comes with its own text, like "12.6 g". Everything else is money.
const show = (bar) => bar.text ?? (bar.amount > 0 ? money(bar.amount) : '₹0')

// chart is { title, kind, bars: [{ label, short, amount, text }], most }. The server did all the sums.
export default function SpendChart({ chart }) {
  const { title, kind, bars, rest, table } = chart
  const most = chart.most || Math.max(...bars.map((bar) => bar.amount), 1)
  const [picked, setPicked] = useState(bars.findIndex((bar) => bar.amount === most))
  const size = (bar) => `${(bar.amount / most) * 100}%`

  const rows = (
    <table>
      <tbody>
        {bars.map((bar) => (
          <tr key={bar.label}><th scope="row">{bar.label}</th><td>{show(bar)}</td></tr>
        ))}
      </tbody>
    </table>
  )

  if (table) {
    return (
      <figure className="chart">
        <figcaption>{title}</figcaption>
        {rows}
        {rest && <p className="soft">{rest}</p>}
      </figure>
    )
  }

  if (kind === 'parts') {
    return (
      <figure className="chart">
        <figcaption>{title}</figcaption>
        <ul className="parts">
          {bars.map((bar) => (
            <li key={bar.label}>
              <span>{bar.label}</span>
              <strong>{show(bar)}</strong>
              <span className="part-bar" style={{ width: size(bar) }} aria-hidden="true" />
            </li>
          ))}
        </ul>
        {rest && <p className="soft">{rest}</p>}
      </figure>
    )
  }

  // With many days, only every fifth date is written, so that they do not touch
  const every = bars.length > 12 ? 5 : 1
  const now = bars[picked] ?? bars[0]
  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <p className="picked" role="status">{now.label}: <strong>{show(now)}</strong></p>
      <div className="columns">
        {bars.map((bar, i) => (
          <button
            key={bar.label}
            className="column"
            aria-label={`${bar.label}: ${show(bar)}`}
            aria-pressed={i === picked}
            onClick={() => setPicked(i)}
            onMouseEnter={() => setPicked(i)}
            onFocus={() => setPicked(i)}
          >
            <span className="column-space"><span className="column-bar" style={{ height: size(bar) }} /></span>
            <span className="column-name">{i % every === 0 ? bar.short : ''}</span>
          </button>
        ))}
      </div>
      <details>
        <summary>Show as a list</summary>
        {rows}
      </details>
    </figure>
  )
}
