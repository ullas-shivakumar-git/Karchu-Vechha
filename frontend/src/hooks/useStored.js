import { useEffect, useState } from 'react'

// Like useState, but the value is also kept on this phone
export function useStored(key, empty) {
  const [value, setValue] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(key)) ?? empty
    } catch {
      return empty
    }
  })

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(value))
  }, [key, value])

  return [value, setValue]
}
