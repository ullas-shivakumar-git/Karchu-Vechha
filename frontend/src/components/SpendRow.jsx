import { ICONS, money, showDay } from '../utils/entries'

// One spend on one line. Used in the list, and when you choose between matches.
export default function SpendRow({ spend, onClick, disabled }) {
  const details = [showDay(spend.date_posted), spend.confirmed ? spend.category : 'Not checked yet']
  return (
    <button className="row" onClick={onClick} disabled={disabled}>
      <span className="icon" aria-hidden="true">{ICONS[spend.category] ?? ICONS.Other}</span>
      <span className="row-text">
        <strong>{spend.item || 'No name'}</strong>
        <small>{details.filter(Boolean).join(' · ')}</small>
      </span>
      <strong>{money(spend.amount)}</strong>
    </button>
  )
}
