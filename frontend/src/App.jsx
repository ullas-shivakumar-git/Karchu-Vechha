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

export default function App() {
  const [view, setView] = useState('chat')
  const [mic, setMic] = useState('idle')
  const [failed, setFailed] = useState(null) // what to send again if they tap Try again
  const spends = useSpends()
  const chat = useChat()

  async function handleWords(said) {
    stopSpeaking()
    setFailed(null)
    setMic('working')
    setView('chat')
    try {
      const saved = spends.entries.filter((entry) => entry.confirmed)
      const data = await sendWords(said, saved, recentChat(chat.messages))
      const steps = stepsFrom(data)
      if (said.audio) chat.say('you', data.text) // already in the chat when they try again
      if (data.answer) chat.say('app', data.answer, true, data.charts)
      if (data.question) chat.say('app', data.question, false, [], data.language)
      if (steps.length > 0) chat.say('app', replyTo(steps, Boolean(data.answer)))
      if (data.error) {
        chat.say('error', data.error)
        if (steps.length === 0) setFailed({ text: data.text, language: data.language })
      }
      chat.askAbout(steps) // this opens the card stack
      const question = questionIn(data)
      if (question) speak(question, data.language)
    } catch (err) {
      chat.say('error', err.message)
      setFailed(said)
    } finally {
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
          <ChatBox messages={chat.messages} working={mic === 'working'} onUndo={handleUndo} onHear={speak} onRetry={failed && (() => handleWords(failed))} />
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
