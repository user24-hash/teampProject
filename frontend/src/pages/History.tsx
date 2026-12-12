import { useEffect, useState } from 'react'
import { api, showDate } from '../api'
import DateBox from '../DateBox'
import useDelayed from '../useDelayed'

export const when = (iso: string) =>
  `${showDate(iso)} ${iso.slice(11, 16)}`

export default function History() {
  const [rows, setRows] = useState<any[]>([])
  const [q, setQ] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [shown, setShown] = useState(200)
  const [error, setError] = useState('')
  const search = useDelayed(q)
  const query = new URLSearchParams(Object.entries({ q: search, start: from, end: to }).filter(([, v]) => v)).toString()

  useEffect(() => {
    let latest = true
    api(`history?${query}`)
      .then((r) => { if (latest) { setRows(r); setError('') } })
      .catch((e) => latest && setError(e.message))
    return () => { latest = false }
  }, [query])

  return (
    <section>
      <div className="toolbar">
        <h1>History</h1>
        <a className="button excel" href={`/api/history/export.xlsx?${query}`}>⬇ Export to Excel</a>
      </div>
      <div className="filters">
        <input type="search" placeholder="Search…" aria-label="Search history" value={q} onChange={(e) => setQ(e.target.value)} />
        <label>From <DateBox value={from} onChange={setFrom} /></label>
        <label>To <DateBox value={to} onChange={setTo} /></label>
        <span className="muted">{rows.length} changes, newest first</span>
      </div>
      <p className="muted">Every add, edit and delete. There is no login, so it shows the computer's address, not a name.</p>
      {error && <p className="error">{error}</p>}
      <div className="table-wrap">
        <table className="log">
          <thead><tr><th>When</th><th>Action</th><th>Type</th><th>Entry</th><th>Details</th><th>Computer</th></tr></thead>
          <tbody>
            {rows.slice(0, shown).map((r) => (
              <tr key={r.id} className={r.action === 'Deleted' ? 'warn' : ''}>
                <td data-label="When" className="date">{when(r.at)}</td>
                <td data-label="Action">{r.action}</td>
                <td data-label="Type">{r.what}</td>
                <td data-label="Entry">{r.title}</td>
                <td data-label="Details" className="details">{r.changes}</td>
                <td data-label="Computer">{r.computer}</td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={6} className="muted">No changes recorded yet.</td></tr>}
          </tbody>
        </table>
      </div>
      {rows.length > shown && <p><button onClick={() => setShown(shown + 200)}>Show more</button></p>}
    </section>
  )
}
