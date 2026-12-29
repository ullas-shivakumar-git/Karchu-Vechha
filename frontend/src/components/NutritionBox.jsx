import { useState } from 'react'
import { getNutrition } from '../services/api'
import { LANGUAGES } from '../utils/languages'

const LAST = 10 // the server takes at most 10 spends
const FOOD = ['Groceries', 'Eating out']

export default function NutritionBox({ entries }) {
  const [language, setLanguage] = useState('en-IN')
  const [answer, setAnswer] = useState(null) // { answer, rows, left_out, note, language }
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const saved = entries.filter((entry) => entry.confirmed && FOOD.includes(entry.category)).slice(-LAST)

  async function handleClick() {
    setError('')
    setAnswer(null)
    setLoading(true)
    try {
      const data = await getNutrition(saved, language)
      setAnswer({ ...data, language })
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="entries">
      <h2>What your money bought</h2>
      <p className="soft" id="nutrition-language">Nutrition in your last {LAST} food spends. Choose a language:</p>
      <div className="chips chips-wrap" role="group" aria-labelledby="nutrition-language">
        {LANGUAGES.map(({ code, own, name }) => (
          <button key={code} className="chip" lang={code} aria-label={name} aria-pressed={code === language} disabled={loading} onClick={() => setLanguage(code)}>
            {own}
          </button>
        ))}
      </div>
      <button className="button button-main" disabled={loading || saved.length === 0} onClick={handleClick}>
        {loading ? 'Checking...' : 'Check nutrition'}
      </button>
      {saved.length === 0 && <p className="soft">Save a food spend first.</p>}
      {answer && (
        <div className="card nutrition" lang={answer.language}>
          <p><strong>{answer.answer}</strong></p>
          {answer.rows.length > 0 && (
            <ul>
              {answer.rows.map((row) => (
                <li key={row.name}>
                  <span className="row-text"><strong>{row.name}</strong><small>{[row.weight, row.paid].filter(Boolean).join(' · ')}</small></span>
                  <span className="amounts"><strong>{row.protein}</strong><small>{row.energy}</small></span>
                  {row.cost && <small className="cost">{row.cost}</small>}
                </li>
              ))}
            </ul>
          )}
          {answer.left_out && <p className="soft">{answer.left_out}</p>}
          {answer.note && <p className="soft">{answer.note}</p>}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
