import { useEffect, useRef } from 'react'
import NutritionChart from './NutritionChart'
import SpendChart from './SpendChart'

// Only the last message can be undone, and only the newest change to each spend
function canUndo(result, results) {
  const newest = results.findLast((one) => one.id === result.id && !one.undone)
  return Boolean(result.id) && newest === result
}

export default function ChatBox({ messages, working, onUndo, onHear, onRetry }) {
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
  }, [messages, working, onRetry])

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
      {onRetry && !working && <button className="retry" onClick={onRetry}>Try again</button>}
      {working && <p className="bubble soft">Working it out...</p>}
      <div ref={endRef} className="chat-end" />
    </section>
  )
}
