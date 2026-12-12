import { useCallback, useEffect, useRef, useState } from 'react'
import { api, Row, showDate, todayIso } from '../api'

/** Every hired vehicle against every day of one month. Rent counts only the days marked P. */
export default function HireMonth() {
  const [month, setMonth] = useState(() => todayIso().slice(0, 7))
  const [data, setData] = useState<{ month: string; hires: Row[]; vehicles: Row[]; marks: Row[]; paid: Row[] }>(
    { month: '', hires: [], vehicles: [], marks: [], paid: [] })
  const [error, setError] = useState('')
  const latest = useRef(0)

  const [year, number] = month.split('-').map(Number)
  const days = Array.from({ length: new Date(year, number, 0).getDate() }, (_, i) => `${month}-${String(i + 1).padStart(2, '0')}`)
  const first = days[0]
  const last = days[days.length - 1]

  const load = useCallback(async () => {
    const request = ++latest.current
    try {
      const [hires, vehicles, marks, pay] = await Promise.all([
        api<Row[]>('hires'), api<Row[]>('vehicles'), api<Row[]>(`pay/hire-days?month=${month}`), api('pay'),
      ])
      if (request !== latest.current) return
      setData({ month, hires, vehicles, marks, paid: pay.payments.filter((p: Row) => p.kind === 'rent' && p.from_date) })
      setError('')
    } catch (e) {
      if (request === latest.current) setError((e as Error).message)
    }
  }, [month])
  useEffect(() => { load() }, [load])

  const ready = data.month === month
  const used = new Set((ready ? data.marks : []).map((m) => `${m.hire_id} ${m.date}`))
  const shown = ready ? data.hires.filter((h) => h.start_date <= last && (!h.end_date || h.end_date >= first)) : []
  const paid = (id: number, day: string) => data.paid.some((p) => p.hire_id === id && p.from_date <= day && day <= p.to_date)

  async function mark(hire: number, date: string, on: boolean) {
    try {
      await api('pay/hire-days', 'POST', { date, hire_id: hire, used: on })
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
        <span className="muted">Click a box to mark P (present), click again to remove it · grey boxes are paid and closed</span>
        <a className="button excel" href={`/api/pay/hire-month.xlsx?month=${month}`}>⬇ Export to Excel</a>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="month-grid">
        <table>
          <thead>
            <tr><th>Vehicle</th>{days.map((day) => <th key={day}>{Number(day.slice(8))}</th>)}<th className="num">Days present</th></tr>
          </thead>
          <tbody>
            {shown.map((h) => {
              const number = data.vehicles.find((v) => v.id === h.vehicle_id)?.vehicle_no
              return (
                <tr key={h.id}>
                  <th scope="row">{number} <em className="muted">{h.rented_from}</em></th>
                  {days.map((day) => {
                    const on = used.has(`${h.id} ${day}`)
                    return (
                      <td key={day} className={paid(h.id, day) ? 'paid' : ''}>
                        {/* no box on days it was not hired */}
                        {h.start_date <= day && (!h.end_date || day <= h.end_date) && (
                          <button aria-label={`${number}, ${showDate(day)}`} aria-pressed={on} className={on ? 'on' : ''}
                            disabled={day > todayIso() || paid(h.id, day)} onClick={() => mark(h.id, day, !on)}>{on ? 'P' : ''}</button>
                        )}
                      </td>
                    )
                  })}
                  <td className="num"><b>{days.filter((day) => used.has(`${h.id} ${day}`)).length}</b></td>
                </tr>
              )
            })}
            {ready && !shown.length && <tr><td colSpan={days.length + 2} className="muted">No vehicle was hired in this month. Add it under Hire and rent.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  )
}
