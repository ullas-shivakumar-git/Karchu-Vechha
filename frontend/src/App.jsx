import { useState } from 'react'
import './App.css'
import VoiceBox from './components/VoiceBox'
import OutputBox from './components/OutputBox'
import SpendList from './components/SpendList'
import { useSpends } from './hooks/useSpends'
import NutritionBox from './components/NutritionBox'



export default function App() {
  const [text, setText] = useState('')
  const {entries , addEntries, changeEntry, addSummary, removeEntry} = useSpends()

  
  function handleResults(data) {
    setText(data.text)
    addEntries(data.entries.length > 0 ? data.entries : [{}])
  }

  return (
    <main className="page">
      <header className="page-header">
        <h1>Karchu Vechha</h1>
        <p>Say what you bought, in your own language.</p>
      </header>
      <VoiceBox onResult={handleResults}/>
      {text && <OutputBox text={text} onClear={() => setText('')}/>}
      <NutritionBox entries={entries}/>
      <SpendList
        entries={entries}
        onAdd={addEntries}
        onChange={changeEntry}
        onSummary={addSummary}
        onRemove={removeEntry}
      />
    </main>
  )

}
  