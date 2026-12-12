import { useCallback, useEffect, useRef, useState } from 'react'
import { api, Row, showDate, todayIso } from '../api'
import { SHORT, STATUSES } from './Attendance'

/** Every driver against every day of one month. */
export default function MonthRecord() {
  const [month, setMonth] = useState(() => todayIso().slice(0, 7))
  const [data, setData] = useState<{ month: string; drivers: Row[]; marks: Row[]; paid: Row[] }>({ month: '', drivers: [], marks: [], paid: [] })
  const [error, setError] = useState('')
  const latest = useRef(0)

  const [year, number] = month.split('-').map(Number)
  const days = Array.from({ length: new Date(year, number, 0).getDate() }, (_, i) => `${month}-${String(i + 1).padStart(2, '0')}`)
  const last = days[days.length - 1]

  const load = useCallback(async () => {
    const request = ++latest.current
    try {
      const [drivers, marks, pay] = await Promise.all([
        api<Row[]>('drivers'), api<Row[]>(`attendance?from=${month}-01&to=${last}`), api('pay'),
      ])
      if (request !== latest.current) return
      setData({ month, drivers, marks, paid: pay.payments.filter((p: Row) => p.kind === 'salary' && p.from_date) })
      setError('')
    } catch (e) {
      if (request === latest.current) setError((e as Error).message)
    }
  }, [month, last])
  useEffect(() => { load() }, [load])

  const ready = data.month === month
  const marks = new Map((ready ? data.marks : []).map((m) => [`${m.driver_id} ${m.date}`, m.status as string]))
  const shown = data.drivers.filter((d) => d.active || days.some((day) => marks.has(`${d.id} ${day}`)))
  const paid = (id: number, day: string) => data.paid.some((p) => p.driver_id === id && p.from_date <= day && day <= p.to_date)

  async function mark(driver: number, date: string, status: string) {
    try {
      await api('attendance/mark', 'POST', { date, driver_ids: [driver], status })
    } catch (e) {
      window.alert((e as Error).message)
    }
    load()
  }

  const go = (step: number) => setMonth(new Date(Date.UTC(year, number - 1 + step, 1)).toISOString().slice(0, 7))

  return (
    <>
      <div className="filters">
        <button aria-label="Previous month" onClick={() => go(-1)}>‹</button>
        <label>Month <input type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} /></label>
        <button aria-label="Next month" onClick={() => go(1)}>›</button>
        <span className="muted">P present · ½ half day · L leave · A absent · grey boxes are paid and closed</span>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="month-grid">
        <table>
          <thead>
            <tr><th>Driver</th>{days.map((day) => <th key={day}>{Number(day.slice(8))}</th>)}<th className="num">Days worked</th></tr>
          </thead>
          <tbody>
            {shown.map((d) => {
              const own = days.map((day) => marks.get(`${d.id} ${day}`) ?? '')
              return (
                <tr key={d.id}>
                  <th scope="row">{d.name}</th>
                  {days.map((day, i) => (
                    <td key={day} className={paid(d.id, day) ? 'paid' : ''}>
                      <select aria-label={`${d.name}, ${showDate(day)}`} className={own[i].split(' ')[0]} value={own[i]}
                        disabled={!ready || paid(d.id, day)} onChange={(e) => mark(d.id, day, e.target.value)}>
                        <option value=""> </option>
                        {STATUSES.map((s) => <option key={s} value={s}>{SHORT[s]}</option>)}
                      </select>
                    </td>
                  ))}
                  <td className="num"><b>{own.filter((s) => s === 'Present').length + own.filter((s) => s === 'Half day').length / 2}</b></td>
                </tr>
              )
            })}
            {ready && !shown.length && <tr><td colSpan={days.length + 2} className="muted">No drivers yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  )
}
