import { useStored } from './useStored'

const KEEP = 50 // messages kept on the phone

export function useChat() {
  const [messages, setMessages] = useStored('karchu-vechha-chat', [])
  const [steps, setSteps] = useStored('karchu-vechha-steps', []) // cards waiting to be checked

  // from is 'you', 'app' or 'error'. results fills up as the cards are checked.
  // asked is the language of a question that the app asks. The next thing they say is the reply.
  function say(from, text, isAnswer = false, charts = [], asked = null) {
    const message = { id: crypto.randomUUID(), from, text, results: [], isAnswer, charts, asked }
    setMessages((old) => [...old, message].slice(-KEEP))
  }

  function askAbout(newSteps) {
    setSteps(newSteps.map((step) => ({ ...step, key: crypto.randomUUID() })))
  }

  // Write what happened in the last message, then show the next card
  function finishStep(result) {
    const done = { ...result, key: crypto.randomUUID() }
    setMessages((old) =>
      old.map((message, i) =>
        i === old.length - 1 ? { ...message, results: [...message.results, done] } : message,
      ),
    )
    setSteps((old) => old.slice(1))
  }

  function markUndone(key) {
    setMessages((old) =>
      old.map((message) => ({
        ...message,
        results: message.results.map((one) => (one.key === key ? { ...one, undone: true } : one)),
      })),
    )
  }

  return { messages, steps, say, askAbout, finishStep, markUndone }
}
