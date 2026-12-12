import { useEffect, useState } from 'react'

/** The value once typing has paused. Clearing it applies at once. */
export default function useDelayed(value: string) {
  const [delayed, setDelayed] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDelayed(value), 300)
    return () => clearTimeout(timer)
  }, [value])
  return value && delayed
}
