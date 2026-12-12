import { useEffect, useState } from 'react'
import { api, Row, showDate, showTime, todayIso } from '../api'
import DateBox from '../DateBox'

const STATES = ['All', 'Free', 'Planned', 'With staff']

/** Every vehicle on one day: free, planned for a guest or demo, or given to staff and not back. */
export default function VehicleStatus() {
  const [day, setDay] = useState(todayIso)
  const [state, setState] = useState('All')
  const [type, setType] = useState('')
  const [data, setData] = useState<Row[][] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all(['vehicles', 'drivers', 'trips', 'demo-sessions', 'vehicle-register'].map((name) => api<Row[]>(name)))
      .then(setData)
      .catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error">{error}</p>
  if (!data) return <p className="muted">Loading…</p>
  const [vehicles, drivers, trips, demos, register] = data

  const bookings = [
    ...trips.map((t) => ({ ...t, at: t.time, what: `${t.direction} of ${t.guest_name}` })),
    ...demos.map((d) => ({ ...d, at: d.pickup_time || d.start_time, what: `Demo at ${d.location}` })),
  ].filter((b: Row) => b.date === day && b.status !== 'Cancelled')
    .sort((a: Row, b: Row) => (a.at ?? '').localeCompare(b.at ?? ''))

  const rows = vehicles.filter((v) => !type || v.wheels === type)
    .sort((a, b) => b.wheels.localeCompare(a.wheels) || a.vehicle_no.localeCompare(b.vehicle_no))
    .map((v) => {
      const own: Row[] = bookings.filter((b: Row) => b.vehicle_id === v.id)
      const out = register.find((r) => r.vehicle_id === v.id && !r.time_in && r.date <= day)
      const status = out ? 'With staff' : own.some((b) => b.status === 'Pending') ? 'Planned' : 'Free'
      return { v, own, out, status }
    })
  const count = (s: string) => rows.filter((r) => s === 'All' || r.status === s).length
  const nameOf = (id: number) => drivers.find((d) => d.id === id)?.name
  const noCar = bookings.filter((b: Row) => !b.vehicle_id && b.status === 'Pending' && b.needs_car !== false)

  return (
    <section>
      <h1>Vehicle Status</h1>
      <div className="filters">
        <label>Date <DateBox value={day} onChange={setDay} /></label>
        <label>Type{' '}
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All</option><option>4W</option><option>2W</option>
          </select>
        </label>
        <div className="tabs" role="group" aria-label="Show">
          {STATES.map((s) => (
            <button key={s} aria-pressed={state === s} className={state === s ? 'primary' : ''} onClick={() => setState(s)}>{s} ({count(s)})</button>
          ))}
        </div>
      </div>
      {noCar.length > 0 && <p className="notice">{noCar.length} booking(s) on {showDate(day)} still have no vehicle.</p>}
      <div className="table-wrap">
        <table className="log status">
          <thead><tr><th>Vehicle</th><th>Type</th><th>Status</th><th>Booked for</th></tr></thead>
          <tbody>
            {rows.filter((r) => state === 'All' || r.status === state).map(({ v, own, out, status }) => (
              <tr key={v.id}>
                <td data-label="Vehicle">{v.vehicle_no} <span className="muted">{v.model}</span></td>
                <td data-label="Type">{v.wheels}</td>
                <td data-label="Status"><b className={status === 'Free' ? 'good' : status === 'Planned' ? 'bad' : ''}>{status}</b></td>
                <td data-label="Booked for">
                  {out && <div>{out.person_name} since {showDate(out.date)}{out.driver_id ? ` · ${nameOf(out.driver_id)}` : ''}</div>}
                  {own.map((b) => (
                    <div key={b.what + b.id}>
                      {b.at ? showTime(b.at) : 'No time'} · {b.what}{b.driver_id ? ` · ${nameOf(b.driver_id)}` : ''}{b.status === 'Done' && ' (done)'}
                    </div>
                  ))}
                </td>
              </tr>
            ))}
            {!count(state) && <tr><td colSpan={4} className="muted">No vehicle here.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  )
}
