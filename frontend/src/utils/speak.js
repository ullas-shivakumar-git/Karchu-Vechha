import { getSpeech } from '../services/api'

const sounds = new Map() // kept until the page closes, so that hearing it again is free
let playing = null
let newest = 0 // a slow sound must not start after a newer one, or after the mic is on

export function stopSpeaking() {
  newest += 1
  playing?.pause()
  playing = null
}

// Say a question aloud. The words are also on the screen, so a problem with the sound changes nothing.
export async function speak(text, language) {
  stopSpeaking()
  const mine = newest
  try {
    const key = `${language} ${text}`
    if (!sounds.has(key)) sounds.set(key, URL.createObjectURL(await getSpeech(text, language)))
    if (mine !== newest) return
    playing = new Audio(sounds.get(key))
    await playing.play()
  } catch (err) {
    console.warn('No sound:', err.message)
  }
}
