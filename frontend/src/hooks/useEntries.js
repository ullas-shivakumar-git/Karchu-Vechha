import { useState } from 'react'
import { newEntry } from '../utils/entries'

export function useEntries() {
    const[entries , setEntries] = useState([])

    function addEntries(found) {
        setEntries((old) => [...old, ...found.map((entry) => newEntry(entry))])
    }

    function changeEntry(changed){
        setEntries((old) => old.map((entry)=>(entry.id == changed.id ? changed : entry)))
    }

    function removeEntry(id) {
        setEntries((old) => old.filter((entry) => entry.id !== id))
    }

    return {entries, addEntries, changeEntry, removeEntry}
}