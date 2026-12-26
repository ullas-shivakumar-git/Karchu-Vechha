import { useRef, useState } from 'react'
import { sendRecording } from '../services/api'

export default function VoiceBox({ onResult }) {
  const [recording, setRecording] = useState(false)
  const [audiourl, setAudioUrl] = useState('')
  const [error, setError] = useState('')
  const recorderRef = useRef(null)

  async function sendAudioToServer(audioBlob) {
    try {
      onResult(await sendRecording(audioBlob))
    } catch (err) {
      setError(err.message)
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

  function stopRecording() {
    if (recorderRef.current) {
      recorderRef.current.stop()
      setRecording(false)
    }
  }

  return (
    <div className="voice">
      <button
        className={recording ? 'mic mic-on' : 'mic'}
        onClick={recording ? stopRecording : startRecording}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
        {recording ? 'Stop Recording' : 'Start Recording'}
      </button>
      {error && <p className="error" role="alert">{error}</p>}
      {audiourl && !recording && <audio controls src={audiourl}></audio>}
    </div>
  )
}