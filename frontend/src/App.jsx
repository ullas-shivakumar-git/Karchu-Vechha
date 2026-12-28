import { useState } from 'react'
import './App.css'
import CardStack from './components/CardStack'
import ChatBox from './components/ChatBox'
import NutritionBox from './components/NutritionBox'
import SpendList from './components/SpendList'
import VoiceBox from './components/VoiceBox'
import { useChat } from './hooks/useChat'
import { useSpends } from './hooks/useSpends'
import { sendWords } from './services/api'
import { money, newEntry } from './utils/entries'
import { speak, stopSpeaking } from './utils/speak'
import { questionIn, recentChat, replyTo, stepsFrom } from './utils/steps'

// The same step again, now with more to say, takes the place of the one before
function addStep(steps, step) {
  const last = steps.findLastIndex((one) => one.step === step.step)
  if (last >= 0 && !steps[last].detail) return steps.with(last, step)
  return [...steps, step]
}

export default function App() {
  const [view, setView] = useState('chat')
  const [mic, setMic] = useState('idle')
  const [failed, setFailed] = useState(null) // what to send again if they tap Try again
  const [doing, setDoing] = useState(null) // while the app works: { hearing, steps }
  const spends = useSpends()
  const chat = useChat()

  async function handleWords(said) {
    stopSpeaking()
    setFailed(null)
    setMic('working')
    setView('chat')
    setDoing({ hearing: Boolean(said.audio), steps: [] })
    const start = Date.now()
    let steps = []
    let words = said // from the moment they are heard, a new try needs no recording
    let trail = null
    // The steps go with the first thing that the app says
    const reply = (text, isAnswer = false, charts = [], asked = null, work = null) => {
      chat.say('app', text, isAnswer, charts, asked, work, trail)
      trail = null
    }
    try {
      const saved = spends.entries.filter((entry) => entry.confirmed)
      const data = await sendWords(said, saved, recentChat(chat.messages), {
        onHeard: (heard) => {
          if (said.audio) chat.say('you', heard.text) // already in the chat when they try again
          words = heard
          setDoing({ hearing: false, steps })
        },
        onStep: (step) => {
          steps = addStep(steps, step)
          setDoing({ hearing: false, steps })
        },
      })
      const cards = stepsFrom(data)
      trail = { steps, seconds: Math.round((Date.now() - start) / 1000) }
      if (data.answer) reply(data.answer, true, data.charts, null, data.work)
      // The server needs its work back with the reply, to go on from there
      if (data.question) reply(data.question, false, [], data.language || 'en-IN', data.answer ? null : data.work)
      if (data.error) {
        chat.say('error', data.error)
        if (cards.length === 0) setFailed({ text: data.text, language: data.language })
      }
      // This must be the last message, because the cards write their results into it
      if (cards.length > 0) reply(replyTo(cards, Boolean(data.answer)))
      chat.askAbout(cards) // this opens the card stack
      const question = questionIn(data)
      if (question) speak(question, data.language)
    } catch (err) {
      chat.say('error', err.message)
      setFailed(words)
    } finally {
      setDoing(null)
      setMic('idle')
    }
  }

  function openCard(message, step) {
    setView('chat') // the chat shows again after the card
    chat.say('app', message)
    chat.askAbout([step])
  }

  // Remember the old spend and its place, so that it can be undone
  function finish(text, spend, before) {
    const index = spends.entries.findIndex((entry) => entry.id === spend.id)
    chat.finishStep({ id: spend.id, text, before: before ?? null, index })
  }

  function handleSave(spend, before) {
    const price = money(spend.amount)
    const oldPrice = before && money(before.amount)
    let text = `Saved ${spend.item} ${price}`
    if (before) text = `Changed ${spend.item} ${oldPrice === price ? price : `${oldPrice} → ${price}`}`
    finish(text, spend, before)
    spends.saveEntry(spend)
  }

  function handleDelete(before) {
    finish(`Deleted ${before.item || 'the spend'}`, before, before)
    spends.removeEntry(before.id)
  }

  function handleSkip(spend, before) {
    const text = before ? `No change to ${before.item || 'the spend'}` : `Skipped ${spend?.item || 'this one'}`
    chat.finishStep({ text }) // no id, so nothing to undo
  }

  function handleUndo(result) {
    spends.putBack(result)
    chat.markUndone(result.key)
  }

  if (chat.steps.length > 0) {
    return (
      <main className="page">
        <CardStack
          steps={chat.steps}
          done={chat.messages.at(-1)?.results.length ?? 0}
          entries={spends.entries}
          onSave={handleSave}
          onDelete={handleDelete}
          onSkip={handleSkip}
        />
      </main>
    )
  }

  return (
    <main className="page">
      <header className="top">
        <h1>Karchu Vechha</h1>
        <nav className="tabs">
          <button aria-pressed={view === 'chat'} onClick={() => setView('chat')}>Chat</button>
          <button aria-pressed={view === 'spends'} onClick={() => setView('spends')}>Spends</button>
        </nav>
      </header>
      <div className="content">
        {view === 'chat' ? (
          <ChatBox messages={chat.messages} doing={doing} onUndo={handleUndo} onHear={speak} onRetry={failed && (() => handleWords(failed))} />
        ) : (
          <>
            <SpendList
              entries={spends.entries}
              status={spends.status}
              locked={mic !== 'idle'}
              onAdd={() => openCard('Adding a spend by hand.', { entry: newEntry(), edit: true })}
              onOpen={(entry) => openCard(`Opening ${entry.item || 'a spend'}.`, { ids: [entry.id], edit: true })}
              onSummary={spends.saveEntry}
            />
            <NutritionBox entries={spends.entries} />
          </>
        )}
      </div>
      <VoiceBox mic={mic} setMic={setMic} onStart={stopSpeaking} onAudio={(audio) => handleWords({ audio })} onError={(text) => chat.say('error', text)} />
    </main>
  )
}
