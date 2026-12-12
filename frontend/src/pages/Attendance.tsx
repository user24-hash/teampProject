import { useCallback, useEffect, useRef, useState } from 'react'
import { api, Row, showDate, todayIso } from '../api'
import DateBox from '../DateBox'
import PayPanel from '../PayPanel'
import MonthRecord from './MonthRecord'

export const STATUSES = ['Present', 'Half day', 'Leave', 'Absent']
export const SHORT: Record<string, string> = { Present: 'P', 'Half day': '½', Leave: 'L', Absent: 'A' }
const TABS = [['mark', 'Mark attendance'], ['month', 'Month record'], ['salary', 'Salary']] as const

/** 2026-12-31 + 1 -> 2027-01-01 */
const shift = (iso: string, days: number) => {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10)
}

export default function Attendance() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('mark')
  return (
    <section>
      <div className="toolbar">
        <h1>Driver attendance</h1>
        <a className="button excel" href={`/api/reports/attendance.xlsx`}>⬇ Export to Excel</a>
      </div>
      <div className="tabs" role="group" aria-label="Attendance views">
        {TABS.map(([key, label]) => (
          <button key={key} aria-pressed={tab === key} className={tab === key ? 'primary' : ''} onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      {tab === 'mark' ? <DayMarks /> : tab === 'month' ? <MonthRecord /> : <PayPanel kind="salary" version={tab} />}
    </section>
  )
}

function DayMarks() {
  const [day, setDay] = useState(todayIso)
  const [drivers, setDrivers] = useState<Row[]>([])
  const [loaded, setLoaded] = useState<{ day: string; marks: Row[] }>({ day: '', marks: [] })
  const [error, setError] = useState('')
  const latest = useRef(0)

  const load = useCallback(async () => {
    if (!day) return
    const request = ++latest.current
    try {
      const [d, m] = await Promise.all([api<Row[]>('drivers'), api<Row[]>(`attendance?date=${day}`)])
      if (request !== latest.current) return
      setDrivers(d)
      setLoaded({ day, marks: m })
      setError('')
    } catch (e) {
      if (request === latest.current) setError((e as Error).message)
    }
  }, [day])
  useEffect(() => { load() }, [load])
  // After a save, reload the day chosen by then, not the day that was saved.
  const current = useRef(load)
  current.current = load

  // While another day is loading, show nothing as marked and let nothing be clicked.
  const ready = loaded.day === day
  const marks = ready ? loaded.marks : []
  const statusOf = (id: number) => marks.find((m) => m.driver_id === id)?.status ?? ''
  const shown = drivers.filter((d) => d.active || statusOf(d.id))
  const unmarked = shown.filter((d) => !statusOf(d.id))

  async function mark(ids: number[], status: string) {
    try {
      await api('attendance/mark', 'POST', { date: day, driver_ids: ids, status })
    } catch (e) {
      window.alert((e as Error).message)
    }
    current.current()
  }

  return (
    <>
      <div className="filters">
        <button aria-label="Previous day" disabled={!day} onClick={() => setDay(shift(day, -1))}>‹</button>
        <label>Date <DateBox value={day} onChange={setDay} /></label>
        <button aria-label="Next day" disabled={!day} onClick={() => setDay(shift(day, 1))}>›</button>
        <button disabled={!ready || !unmarked.length}
          onClick={() => window.confirm(`Mark ${unmarked.length} driver(s) as Present on ${showDate(day)}?`) && mark(unmarked.map((d) => d.id), 'Present')}>
          Mark the rest Present ({unmarked.length})
        </button>
        <span>{STATUSES.map((s) => `${s}: ${shown.filter((d) => statusOf(d.id) === s).length}`).join(' · ')}</span>
      </div>
      <p className="muted">P present · ½ half day · L leave · A absent. Click a mark again to remove it.</p>
      {error && <p className="error">{error}</p>}
      <div className="table-wrap">
        <table className="log compact">
          <thead><tr><th>Driver</th><th>Attendance</th></tr></thead>
          <tbody>
            {shown.map((d) => (
              <tr key={d.id}>
                <td data-label="Driver">{d.name}</td>
                <td className="marks">
                  {STATUSES.map((s) => (
                    <button key={s} disabled={!ready} aria-label={s} title={s} aria-pressed={statusOf(d.id) === s}
                      className={statusOf(d.id) === s ? `on ${s.split(' ')[0]}` : ''}
                      onClick={() => mark([d.id], statusOf(d.id) === s ? '' : s)}>{SHORT[s]}</button>
                  ))}
                </td>
              </tr>
            ))}
            {!shown.length && <tr><td colSpan={2} className="muted">No drivers yet. Add them on the Drivers screen.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  )
}
