import { useRef } from 'react'

const LABELS = { idle: 'Tap to speak', recording: 'Listening. Tap to stop', working: 'Working it out...' }

// mic is 'idle', 'recording' or 'working'. App keeps it, because other parts need it too.
export default function VoiceBox({ mic, setMic, onStart, onAudio, onError }) {
  const recorderRef = useRef(null)

  async function startRecording() {
    onStart() // or the mic would hear the app talking
    setMic('recording')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      const audioChunks = []
      recorder.ondataavailable = (event) => {
        audioChunks.push(event.data)
      }
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop())
        onAudio(new Blob(audioChunks, { type: recorder.mimeType }))
      }
      recorderRef.current = recorder
      recorder.start()
    } catch (err) {
      setMic('idle')
      onError('I could not use the microphone: ' + err.message)
    }
  }

  function stopRecording() {
    // The recorder is not ready until the person allows the microphone
    if (recorderRef.current?.state !== 'recording') return
    setMic('working')
    recorderRef.current.stop()
  }

  return (
    <div className="voice">
      <button
        className={mic === 'recording' ? 'mic mic-on' : 'mic'}
        aria-label={LABELS[mic]}
        disabled={mic === 'working'}
        onClick={mic === 'recording' ? stopRecording : startRecording}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          {mic === 'recording' ? (
            <rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor" />
          ) : (
            <>
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
            </>
          )}
        </svg>
      </button>
      <span className="soft">{LABELS[mic]}</span>
    </div>
  )
}
