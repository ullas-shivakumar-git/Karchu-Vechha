import { useEffect , useState } from 'react'
import { newEntry } from '../utils/entries'

const STORAGE_KEY = 'karchu-vechha-entries'

export function useSpends() {
    const[entries , setEntries] = useState(loadEntries)

    useEffect(() => {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(entries))
        }, [entries])

    function loadEntries() {
        try {
            return JSON.parse(localStorage.getItem(STORAGE_KEY)) ?? []
        } catch {
            return []
        }
    }

    function addEntries(found) {
        setEntries((old) => [...old, ...found.map((entry) => newEntry(entry))])
    }

    function changeEntry(changed){
        setEntries((old) => old.map((entry)=>(entry.id == changed.id ? changed : entry)))
    }

    // Only add the summary if the spend was not edited while we waited
    function addSummary(saved, summary) {
        setEntries((old) => old.map((entry) => (entry === saved ? { ...entry, summary } : entry)))
    }

    function removeEntry(id) {
        setEntries((old) => old.filter((entry) => entry.id !== id))
    }

    return {entries, addEntries, changeEntry, addSummary, removeEntry}
}