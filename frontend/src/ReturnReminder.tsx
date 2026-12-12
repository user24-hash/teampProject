import { useCallback, useEffect, useState } from 'react'
import { api, Row, showDate, showTime } from './api'
import Modal from './Modal'

const LATE_AFTER = 90 * 60_000 // first reminder: 1.5 hours after the taken time
const AGAIN_AFTER = 60 * 60_000 // then every hour until the return time is filled
const KEY = 'return-reminder' // when each line was last put off, on this computer

const putOff = (): Record<string, number> => JSON.parse(localStorage.getItem(KEY) ?? '{}')

/** A pop-up for vehicles given to staff and not back. It works while the app is open in a browser. */
export default function ReturnReminder() {
  const [late, setLate] = useState<Row[]>([])

  const check = useCallback(async () => {
    try {
      const [register, vehicles] = await Promise.all([api<Row[]>('vehicle-register'), api<Row[]>('vehicles')])
      const seen = putOff()
      const now = Date.now()
      setLate(register
        .filter((r) => !r.time_in && r.time_out && now - Date.parse(`${r.date}T${r.time_out}`) >= LATE_AFTER && now - (seen[r.id] ?? 0) >= AGAIN_AFTER)
        .map((r) => ({ ...r, number: vehicles.find((v) => v.id === r.vehicle_id)?.vehicle_no })))
    } catch {
      // The screen itself already says when the server cannot be reached.
    }
  }, [])

  useEffect(() => {
    check()
    const timer = window.setInterval(check, 60_000)
    return () => window.clearInterval(timer)
  }, [check])

  if (!late.length) return null

  function later() {
    localStorage.setItem(KEY, JSON.stringify({ ...putOff(), ...Object.fromEntries(late.map((r) => [r.id, Date.now()])) }))
    setLate([])
  }

  return (
    <Modal title="Vehicle not returned" onClose={later}>
      <ul>
        {late.map((r) => (
          <li key={r.id}><b>{r.number}</b>: {r.person_name}, taken {showDate(r.date)} at {showTime(r.time_out)}</li>
        ))}
      </ul>
      <p className="muted">Fill the return time in Vehicle Register when the vehicle is back.</p>
      <div className="actions">
        <button type="button" onClick={later}>Remind me in 1 hour</button>
        <a className="button primary" href="#/register" onClick={later}>Open Vehicle Register</a>
      </div>
    </Modal>
  )
}
