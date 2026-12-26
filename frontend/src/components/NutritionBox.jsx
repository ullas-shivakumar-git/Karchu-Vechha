import { useState } from 'react'
import { getNutrition } from '../services/api'

const LANGUAGES = ['English', 'Kannada', 'Hindi']

export default function NutritionBox({ entries }) {
  const [language, setLanguage] = useState('English')
  const [answer, setAnswer] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const saved = entries.filter((entry) => entry.confirmed).slice(-10)

  async function handleClick() {
    setError('')
    setAnswer('')
    setLoading(true)
    try {
      const data = await getNutrition(saved, language)
      setAnswer(data.answer)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="entries">
      <h2>What your money bought</h2>
      <select className="button" value={language} onChange={(e) => setLanguage(e.target.value)}>
        {LANGUAGES.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
      <button
        className="button button-main"
        disabled={loading || saved.length === 0}
        onClick={handleClick}
      >
        {loading ? 'Checking...' : 'Check nutrition'}
      </button>
      {saved.length === 0 && <p className="hint">Save a spend first.</p>}
      {answer && <p className="heard-text">{answer}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}