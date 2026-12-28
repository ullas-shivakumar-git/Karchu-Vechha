import { useEffect, useState } from 'react'

// Only for fun, between the real steps below them
const WORDS = [
  'Thinking', 'Counting rupees', 'Finding the bill', 'Asking the ledger', 'Sharpening the pencil',
  'Checking the change', 'Reading the small print', 'Shaking the piggy bank', 'Adding it twice',
]
const CHANGE_AFTER = 2400 // milliseconds

export function Logo({ still = false }) {
  return (
    <svg className={still ? 'logo' : 'logo logo-on'} viewBox="0 0 24 24" aria-hidden="true">
      <circle className="logo-ring" cx="12" cy="12" r="10.5" />
      <path className="logo-sign" d="M8.5 7.5h7M8.5 10.5h7M8.5 7.5h2.2a3 3 0 0 1 0 6H8.5l5 4" />
    </svg>
  )
}

function Steps({ steps, working }) {
  return (
    <ol className="steps">
      {steps.map((step, i) => (
        <li key={i} className={working && i === steps.length - 1 ? 'step step-now' : 'step'}>
          {step.step}
          {step.detail && <small>{step.detail}</small>}
        </li>
      ))}
    </ol>
  )
}

// While the app works: a word that changes, the seconds, and what it really does now
export default function Thinking({ steps }) {
  const [seconds, setSeconds] = useState(0)
  const [first] = useState(() => Math.floor(Math.random() * WORDS.length))

  useEffect(() => {
    const start = Date.now()
    const timer = setInterval(() => setSeconds((Date.now() - start) / 1000), 200)
    return () => clearInterval(timer)
  }, [])

  const word = WORDS[(first + Math.floor((seconds * 1000) / CHANGE_AFTER)) % WORDS.length]
  return (
    <div className="bubble thinking">
      <p className="thinking-top">
        <Logo />
        <span key={word} className="word" aria-hidden="true">{word}…</span>
        <span className="soft time" aria-hidden="true">{Math.floor(seconds)}s</span>
      </p>
      <Steps steps={steps} working />
    </div>
  )
}

// After the answer, the steps stay there, closed
export function Trail({ trail }) {
  if (!trail?.steps?.length) return null
  return (
    <details className="counted trail">
      <summary>How I worked ({trail.steps.length} steps, {trail.seconds}s)</summary>
      <Steps steps={trail.steps} />
    </details>
  )
}
