import { useEffect, useState } from 'react'
import { api, rupees, showDate } from './api'
import Modal from './Modal'

const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

interface Result {
  saved: boolean
  format: string
  errors: string[]
  more_errors: number
  notes: string[]
  lists: { name: string; rows: number; first: string | null; last: string | null }[]
  money: { advance: number; billed: number; unbilled: number; balance: number }
}

async function send(file: File, save: boolean): Promise<Result> {
  let response: Response
  try {
    response = await fetch(`/api/import?save=${save}&name=${encodeURIComponent(file.name)}`,
      { method: 'POST', headers: { 'Content-Type': XLSX }, body: file })
  } catch {
    throw new Error('Could not send the file. If you changed it, choose it again. Otherwise check that the app is running.')
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`)
  return body
}

function Dialog({ onClose }: { onClose: (saved: boolean) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const saved = result?.saved ?? false

  async function run(save: boolean) {
    setBusy(true)
    setError('')
    try {
      setResult(await send(file!, save))
    } catch (e) {
      setError((e as Error).message)
      setResult(null)
    }
    setBusy(false)
  }

  return (
    <Modal title="Import from Excel" onClose={() => { if (!busy) onClose(saved) }}>
      {!saved && (
        <label>Excel file (.xlsx)
          <input type="file" accept=".xlsx" disabled={busy}
            onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); setError('') }} />
        </label>
      )}
      {error && <p className="error">{error}</p>}
      {result && (
        <>
          <p>
            <b>{saved ? 'Imported.' : result.errors.length ? 'This file cannot be imported yet. Nothing was saved.' : 'File checked. Nothing is saved yet.'}</b>
            {' '}<span className="muted">{result.format}</span>
          </p>
          {result.errors.length > 0 && (
            <>
              <ul className="import-list bad">{result.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>
              {result.more_errors > 0 && <p className="bad">And {result.more_errors} more.</p>}
            </>
          )}
          {!result.errors.length && (
            <>
              <table className="log">
                <thead><tr><th>List</th><th className="num">Rows</th><th>Dates</th></tr></thead>
                <tbody>
                  {result.lists.map((x) => (
                    <tr key={x.name}>
                      <td data-label="List">{x.name}</td>
                      <td data-label="Rows" className="num">{x.rows}</td>
                      <td data-label="Dates">{x.first && `${showDate(x.first)} to ${showDate(x.last)}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p>
                Advances {rupees(result.money.advance)} · POs {rupees(result.money.billed)} · Not in a PO {rupees(result.money.unbilled)}
                {' '}· <b>Balance in hand {rupees(result.money.balance)}</b>
              </p>
            </>
          )}
          {result.notes.length > 0 && (
            <>
              <p className="notice">Please check these ({result.notes.length}):</p>
              <ul className="import-list">{result.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
            </>
          )}
        </>
      )}
      <div className="actions">
        {saved
          ? <button type="button" className="primary" onClick={() => onClose(true)}>Done</button>
          : (
            <>
              <button type="button" disabled={busy} onClick={() => onClose(false)}>Cancel</button>
              <button type="button" disabled={!file || busy} onClick={() => run(false)}>{busy ? 'Working…' : 'Check file'}</button>
              <button type="button" className="primary" disabled={busy || !result || result.errors.length > 0}
                onClick={() => run(true)}>Import</button>
            </>
          )}
      </div>
    </Modal>
  )
}

/** Shown on the Dashboard only while every list is empty. */
export default function StartImport() {
  const [empty, setEmpty] = useState(false)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    api<{ empty: boolean }>('import/status').then((r) => setEmpty(r.empty)).catch(() => {})
  }, [])
  if (!empty) return null
  return (
    <div className="panel">
      <h2>Start here: load your data</h2>
      <p>Fill the blank format, or use the old workbook (STH Program 2026-27.xlsx) with its layout unchanged.</p>
      <div className="actions left">
        <a className="button" href="/api/import/format.xlsx">⬇ Download blank format</a>
        <button type="button" className="primary" onClick={() => setOpen(true)}>Import from Excel</button>
      </div>
      {open && <Dialog onClose={(saved) => (saved ? window.location.reload() : setOpen(false))} />}
    </div>
  )
}
