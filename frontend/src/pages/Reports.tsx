import { useEffect, useState } from 'react'
import { api, showDate } from '../api'
import DateBox from '../DateBox'

interface Table { title: string; columns: string[]; rows: (string | number)[][]; total: (string | number)[] | null }

export default function Reports() {
  const [list, setList] = useState<{ name: string; title: string }[]>([])
  const [name, setName] = useState(() => window.location.hash.split('/')[2] || 'money-by-day') // e.g. #/reports/checks
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [report, setReport] = useState<{ name: string; title: string; tables: Table[] } | null>(null)
  const [error, setError] = useState('')

  const query = new URLSearchParams(Object.entries({ start: from, end: to }).filter(([, v]) => v)).toString()

  useEffect(() => { api('reports').then(setList).catch((e) => setError(e.message)) }, [])
  useEffect(() => {
    let latest = true
    api(`reports/${name}?${query}`)
      .then((r) => { if (latest) { setReport(r); setError('') } })
      .catch((e) => latest && setError(e.message))
    return () => { latest = false }
  }, [name, query])

  // Only a real calendar date: typed text such as "2026-02-30" must not be shown as 2 March.
  const isDate = (v: string | number) => {
    const t = String(v)
    return /^\d{4}-\d{2}-\d{2}$/.test(t) && !isNaN(Date.parse(t)) && new Date(t).toISOString().startsWith(t)
  }
  const show = (v: string | number) =>
    typeof v === 'number' ? v.toLocaleString('en-IN') : isDate(v) ? showDate(v) : v
  const cells = (row: (string | number)[], columns: string[]) =>
    row.map((v, i) => (
      <td key={i} data-label={v === 'Total' ? undefined : columns[i]} className={typeof v === 'number' ? 'num' : isDate(v) ? 'date' : ''}>{show(v)}</td>
    ))

  return (
    <section>
      <div className="toolbar">
        <h1>Reports</h1>
        <a className="button excel" href={`/api/reports/${name}.xlsx?${query}`}>⬇ Export this report to Excel</a>
        <a className="button excel" href={`/api/reports/full.xlsx?${query}`}>⬇ Full report (all sheets)</a>
        <a className="button" href="/api/export.xlsx">⬇ All data (backup)</a>
        <button onClick={() => window.print()}>Print / PDF</button>
      </div>
      <div className="tabs">
        {list.map((r) => <button key={r.name} className={r.name === name ? 'primary' : ''} onClick={() => setName(r.name)}>{r.title}</button>)}
      </div>
      <div className="filters">
        <label>From <DateBox value={from} onChange={setFrom} /></label>
        <label>To <DateBox value={to} onChange={setTo} /></label>
        <span className="muted">Dates apply to money, expense and guest reports.</span>
      </div>
      {error && <p className="error">{error}</p>}
      {report?.tables.map((t) => (
        <div className="panel" key={report.name + t.title}>
          <h2>{t.title}</h2>
          <div className="table-wrap">
            <table className={t.columns.length > 11 ? 'wide' : ''}>
              <thead><tr>{t.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>
                {t.rows.map((r, i) => <tr key={i}>{cells(r, t.columns)}</tr>)}
                {!t.rows.length && <tr><td colSpan={t.columns.length} className="muted">Nothing to show.</td></tr>}
              </tbody>
              {t.total && <tfoot><tr>{cells(t.total, t.columns)}</tr></tfoot>}
            </table>
          </div>
        </div>
      ))}
    </section>
  )
}
