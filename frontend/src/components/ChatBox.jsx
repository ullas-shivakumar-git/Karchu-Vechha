import { useEffect, useRef } from 'react'
import NutritionChart from './NutritionChart'
import SpendChart from './SpendChart'
import Thinking, { Logo, Trail } from './Thinking'

// Only the last message can be undone, and only the newest change to each spend
function canUndo(result, results) {
  const newest = results.findLast((one) => one.id === result.id && !one.undone)
  return Boolean(result.id) && newest === result
}

// How the app got to a total: every item that went into it. The code on the server filled this in.
function Counted({ work }) {
  const counted = work?.result?.counted
  if (!counted || typeof counted !== 'object' || Array.isArray(counted)) return null
  const items = Object.entries(counted)
  if (items.length === 0) return null
  return (
    <details className="counted">
      <summary>What I counted ({items.length} {items.length === 1 ? 'item' : 'items'})</summary>
      <ul>
        {items.map(([item, total]) => (
          <li key={item}><span>{item}</span><span>{String(total)}</span></li>
        ))}
      </ul>
    </details>
  )
}

// The pages that a fact comes from
function Sources({ work }) {
  const sources = (work?.result?.sources ?? []).filter((one) => String(one.url).startsWith('https://'))
  if (sources.length === 0) return null
  return (
    <details className="counted">
      <summary>Sources ({sources.length})</summary>
      <ul>
        {sources.map(({ title, url }) => (
          <li key={url}><a href={url} target="_blank" rel="noreferrer">{title}</a></li>
        ))}
      </ul>
    </details>
  )
}

export default function ChatBox({ messages, doing, onUndo, onHear, onRetry }) {
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
  }, [messages, doing, onRetry])

  return (
    <section className="chat" role="log" aria-label="Chat">
      <p className="bubble">
        Tell me what you bought, what to change, or ask about your spends. Any Indian language works.
        <small>“Milk 54 rupees and two samosas for 60”</small>
        <small>“Make the auto 100 and delete the coffee”</small>
        <small>“Draw my daily spending for the past week”</small>
      </p>
      {messages.map((message, i) => (
        <div key={message.id} className={`bubble bubble-${message.from}${message.charts?.length ? ' bubble-wide' : ''}`}>
          {message.text}
          {message.asked && <button className="link hear" onClick={() => onHear(message.text, message.asked)}>Hear it again</button>}
          {message.charts?.map((chart) =>
            chart.kind === 'nutrition' ? <NutritionChart key={chart.title} chart={chart} /> : <SpendChart key={chart.title} chart={chart} />,
          )}
          <Counted work={message.work} />
          <Sources work={message.work} />
          <Trail trail={message.trail} />
          {message.results.map((result) => (
            <div key={result.key} className={result.undone ? 'result undone' : 'result'}>
              <span>{result.text}</span>
              {i === messages.length - 1 && canUndo(result, message.results) && (
                <button className="link" onClick={() => onUndo(result)}>Undo</button>
              )}
              {result.undone && <small>Undone</small>}
            </div>
          ))}
        </div>
      ))}
      {onRetry && !doing && <button className="retry" onClick={onRetry}>Try again</button>}
      {doing?.hearing && <p className="bubble bubble-you hearing"><Logo /> Hearing your words…</p>}
      {doing && !doing.hearing && <Thinking steps={doing.steps} />}
      <div ref={endRef} className="chat-end" />
    </section>
  )
}
