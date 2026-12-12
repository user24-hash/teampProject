import { KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react'
import { api, Row, showDate, todayIso } from '../api'
import { KEYS, SHORT, STATUSES } from './Attendance'

/** Every driver against every day of one month. Each click on a box gives the next mark; P, H, L, A and Delete also work. */
export default function MonthRecord() {
  const [month, setMonth] = useState(() => todayIso().slice(0, 7))
  const [data, setData] = useState<{ month: string; drivers: Row[]; marks: Row[]; paid: Row[] }>({ month: '', drivers: [], marks: [], paid: [] })
  const [error, setError] = useState('')
  // Marks typed but not yet confirmed by the server, shown at once so fast typing keeps up.
  const [local, setLocal] = useState<Map<string, string>>(new Map())
  const [restDay, setRestDay] = useState(() => Number(todayIso().slice(8)))
  const latest = useRef(0)
  const queue = useRef<Promise<void>>(Promise.resolve())
  const waiting = useRef(0)
  const grid = useRef<HTMLTableElement>(null)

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
  // A save that finishes after the month was changed must reload the month showing now, not the one it started in.
  const reload = useRef(load)
  reload.current = load

  const ready = data.month === month
  const marks = new Map((ready ? data.marks : []).map((m) => [`${m.driver_id} ${m.date}`, m.status as string]))
  for (const [k, v] of local) if (v) marks.set(k, v); else marks.delete(k)
  const shown = data.drivers.filter((d) => d.active || days.some((day) => marks.has(`${d.id} ${day}`)))
  const paid = (id: number, day: string) => data.paid.some((p) => p.driver_id === id && p.from_date <= day && day <= p.to_date)

  /** Shows the mark now and saves in the order typed; a refused save puts the old mark back. */
  function mark(ids: number[], date: string, status: string) {
    setLocal((old) => new Map([...old, ...ids.map((id) => [`${id} ${date}`, status] as [string, string])]))
    waiting.current++
    queue.current = queue.current.then(async () => {
      try {
        await api('attendance/mark', 'POST', { date, driver_ids: ids, status })
      } catch (e) {
        window.alert((e as Error).message)
        setLocal((old) => { const next = new Map(old); ids.forEach((id) => next.delete(`${id} ${date}`)); return next })
      }
      if (--waiting.current === 0) {
        await reload.current()
        // The saved marks are on screen now. A click made while that reload ran is still on its way: keep what it shows.
        if (waiting.current === 0) setLocal(new Map())
      }
    })
  }

  /** One click: nothing -> Present -> Half day -> Leave -> Absent -> nothing. */
  function click(driver: number, day: string, current: string) {
    if (paid(driver, day) || !ready) return
    const next = current === STATUSES[STATUSES.length - 1] ? '' : STATUSES[STATUSES.indexOf(current) + 1]
    mark([driver], day, next)
  }

  function press(e: KeyboardEvent<HTMLButtonElement>, driver: number, day: string, row: number, col: number) {
    const status = KEYS[e.key.toLowerCase()]
    const move = (r: number, c: number) => {
      e.preventDefault()
      grid.current?.querySelector<HTMLButtonElement>(`[data-cell="${r},${c}"]`)?.focus()
    }
    if (e.ctrlKey || e.altKey || e.metaKey) return
    if (e.key === 'ArrowRight') move(row, col + 1)
    else if (e.key === 'ArrowLeft') move(row, col - 1)
    else if (e.key === 'ArrowDown') move(row + 1, col)
    else if (e.key === 'ArrowUp') move(row - 1, col)
    else if (paid(driver, day) || !ready) return
    else if (status) { e.preventDefault(); mark([driver], day, status) }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); mark([driver], day, '') }
  }

  const go = (step: number) => setMonth(new Date(Date.UTC(year, number - 1 + step, 1)).toISOString().slice(0, 7))
  const restDate = days[Math.min(restDay, days.length) - 1]
  const unmarked = shown.filter((d) => d.active && !marks.has(`${d.id} ${restDate}`) && !paid(d.id, restDate))
  const [focusAt, setFocus] = useState('0,0')
  // The box that takes Tab must exist: after a shorter month or fewer drivers, fall back to the first.
  const [fr, fc] = focusAt.split(',').map(Number)
  const focus = fr < shown.length && fc < days.length ? focusAt : '0,0'

  return (
    <>
      <div className="filters">
        <button aria-label="Previous month" onClick={() => go(-1)}>‹</button>
        <label>Month <input type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} /></label>
        <button aria-label="Next month" onClick={() => go(1)}>›</button>
        <label>Day <select aria-label="Day to mark the rest" value={Math.min(restDay, days.length)} onChange={(e) => setRestDay(Number(e.target.value))}>
          {days.map((day, i) => <option key={day} value={i + 1}>{i + 1}</option>)}
        </select></label>
        <button disabled={!ready || !unmarked.length}
          onClick={() => window.confirm(`Mark ${unmarked.length} driver(s) as Present on ${showDate(restDate)}?`) && mark(unmarked.map((d) => d.id), restDate, 'Present')}>
          Mark the rest Present ({unmarked.length})
        </button>
      </div>
      <p className="muted">
        Click a box to give it the next mark: <b>P</b> present → <b>H</b> half day → <b>L</b> leave → <b>A</b> absent → clear. You can also type <b>P</b>, <b>H</b>, <b>L</b>, <b>A</b> or <b>Delete</b> on a selected box, and move with the arrow keys. Grey boxes are paid and closed.
      </p>
      {error && <p className="error">{error}</p>}
      <div className="month-grid">
        <table ref={grid}>
          <thead>
            <tr><th>Driver</th>{days.map((day) => <th key={day}>{Number(day.slice(8))}</th>)}<th className="num">Days worked</th></tr>
          </thead>
          <tbody>
            {shown.map((d, r) => {
              const own = days.map((day) => marks.get(`${d.id} ${day}`) ?? '')
              return (
                <tr key={d.id}>
                  <th scope="row">{d.name}</th>
                  {days.map((day, i) => (
                    <td key={day} className={paid(d.id, day) ? 'paid' : ''}>
                      <button type="button" data-cell={`${r},${i}`} tabIndex={focus === `${r},${i}` ? 0 : -1}
                        aria-label={`${d.name}, ${showDate(day)}: ${own[i] || 'not marked'}`}
                        className={`cell ${own[i].split(' ')[0]}`} aria-disabled={paid(d.id, day) || !ready}
                        onFocus={() => setFocus(`${r},${i}`)} onClick={() => click(d.id, day, own[i])}
                        onKeyDown={(e) => press(e, d.id, day, r, i)}>{own[i] ? SHORT[own[i]] : ''}</button>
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
