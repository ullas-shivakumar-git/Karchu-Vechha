import { useState } from 'react'
import { getSummary } from '../services/api'
import { useStored } from './useStored'

export function useSpends() {
  const [entries, setEntries] = useStored('karchu-vechha-entries', [])
  const [status, setStatus] = useState({}) // summary messages, by spend id

  async function saveEntry(entry) {
    const saved = { ...entry, confirmed: true, summary: '' }
    setEntries((old) =>
      old.some((one) => one.id === saved.id)
        ? old.map((one) => (one.id === saved.id ? saved : one))
        : [...old, saved],
    )
    setStatus((old) => ({ ...old, [saved.id]: 'Writing a summary...' }))
    let message = ''
    try {
      const data = await getSummary(saved)
      // Only add the summary if the spend was not changed while we waited
      setEntries((old) => old.map((one) => (one === saved ? { ...one, summary: data.summary } : one)))
    } catch (err) {
      message = err.message
    }
    setStatus((old) => ({ ...old, [saved.id]: message }))
  }

  function removeEntry(id) {
    setEntries((old) => old.filter((entry) => entry.id !== id))
  }

  // Undo: bring back the old spend, or remove it if it was new
  function putBack({ id, index, before }) {
    setEntries((old) => {
      const rest = old.filter((entry) => entry.id !== id)
      if (before) rest.splice(index, 0, before)
      return rest
    })
  }

  return { entries, status, saveEntry, removeEntry, putBack }
}
