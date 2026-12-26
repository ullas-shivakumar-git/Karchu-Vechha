import { useRef, useState } from 'react'
import './App.css'

const RUPEE = '₹'

function OutputBox({text}) {
  return <p>You said:{text}</p>
}

function VoiceBox( {onResult} ) {
  const[recording , setRecording] = useState(false)
  const[audiourl , setAudioUrl] = useState('')
  const[error , setError] = useState('')
  const recorderRef = useRef(null)

  async function sendAudioToServer(audioBlob) {
    try {
      console.log('Sending audio to server...')
      const formData = new FormData()
      formData.append('file', audioBlob)
      const response = await fetch('/listen',{method:'POST',body:formData})
      if (!response.ok) {
        throw new Error('Network response was not ok')
      }
      const data = await response.json()
      const list = data.entries.map((entry) => `${entry.item},${entry.brand ?? 'no brand'} , ${RUPEE} ${entry.amount ?? '?'}`)
      onResult(`Transcribed Speech Text: ${data.text} \n Entries Found: ${list || 'no purchases found'}`)
    } catch (error) {
      console.error('Error sending audio to server:', error)
    }
  }

  async function startRecording() {
    setError('')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      const audioChunks = []
      recorder.ondataavailable = (event) => {
        audioChunks.push(event.data)
      }
      recorder.onstop = () => {
        const audioBlob = new Blob(audioChunks, { type: recorder.mimeType })
        setAudioUrl(URL.createObjectURL(audioBlob))
        stream.getTracks().forEach((track) => track.stop())
        sendAudioToServer(audioBlob)
      }
      recorderRef.current = recorder
      recorder.start()
      setRecording(true)
    } catch (err) {
      setError('Error accessing microphone: ' + err.message)
    }
  }

  async function stopRecording() {
    if (recorderRef.current) {
      recorderRef.current.stop()
      setRecording(false)
    }
  }

  return (
    <div>
      <button onClick={recording ? stopRecording : startRecording}>
        {recording ? 'Stop Recording' : 'Start Recording'}
      </button>
      {error && <p style={{ color: 'red' }}>{error}</p>}
      {audiourl && !recording && <audio controls src={audiourl}></audio>}
    </div>
  )
  
}
export default function App() {
  const [text, setText] = useState('')

  return (
    <main>
      <h1>Phele Pata</h1>
      <button onClick={() => setText('Nandini milk, 54 rupees')}>Add Text</button>
      <input value={text} onChange={(e) => setText(e.target.value)} />
      <button onClick={() => setText('')}>Clear</button>
      <OutputBox text={text} />
      <VoiceBox onResult={setText} />
    </main>
  )

}
  