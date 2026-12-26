import { useState } from 'react'
import './App.css'
import VoiceBox from './components/VoiceBox'
import OutputBox from './components/OutputBox'
import EntryList from './components/EntryList'
import { useEntries } from './hooks/useEntries'



export default function App() {
  const [text, setText] = useState('')
  const {entries , addEntries, changeEntry, removeEntry} = useEntries()

  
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

      <EntryList
        entries={entries}
        onAdd={addEntries}
        onChange={changeEntry}
        onRemove={removeEntry}
      />
    </main>
  )

}
  