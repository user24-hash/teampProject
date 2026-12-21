import { FormEvent, useState } from 'react'
import { sum } from './advances'
import { api, Row, rupees, showDate } from './api'
import ColumnMenu from './ColumnMenu'
import Modal from './Modal'

const COLUMNS: [string, string][] = [
  ['category', 'Header'], ['wheels', 'Type'], ['vehicle_no', 'Vehicle'], ['paid_to', 'Paid to'], ['department', 'Department'],
]

/** Every expense not yet in a PO, with a tick for each, heading filters and "Select all" for the lines shown. */
export default function MakePO({ lines, ticked, onClose, onDone }:
  { lines: Row[]; ticked: number[]; onClose: () => void; onDone: () => void }) {
  const [chosen, setChosen] = useState(() => new Set(ticked))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [shown, setShown] = useState(100)
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [filters, setFilters] = useState<Record<string, string>>({})
  const [find, setFind] = useState('')

  const words = find.trim().toLowerCase()
  const visible = lines.filter((x) => (!from || x.date >= from) && (!to || x.date <= to)
    && Object.entries(filters).every(([name, v]) => !v || String(x[name] ?? '') === v)
    && (!words || [showDate(x.date), ...COLUMNS.map(([n]) => x[n]), x.amount].join(' ').toLowerCase().includes(words)))
  const filtered = Boolean(from || to || words || Object.values(filters).some(Boolean))
  const picked = lines.filter((x) => chosen.has(x.id))
  const hidden = picked.filter((x) => !visible.includes(x)).length
  const all = visible.length > 0 && visible.every((x) => chosen.has(x.id))

  const toggle = (ids: number[], on: boolean) =>
    setChosen((old) => {
      const next = new Set(old)
      ids.forEach((id) => (on ? next.add(id) : next.delete(id)))
      return next
    })

  /** The ▾ of a heading: the values among the not-billed lines to pick from. */
  const menu = (field: string, label: string) => {
    const used = [...new Set(lines.map((x) => x[field]).filter((v) => v !== null && v !== undefined && v !== ''))]
    const choices = used.map((v) => ({ value: String(v), label: typeof v === 'number' ? v.toLocaleString('en-IN') : String(v) }))
      .sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }))
    return <ColumnMenu label={label} kind={field === 'amount' ? 'number' : 'text'} choices={choices}
      value={filters[field] ?? ''} onPick={(v) => setFilters({ ...filters, [field]: v })} />
  }

  async function create(event: FormEvent) {
    event.preventDefault()
    if (!picked.length) return setError('Tick at least one expense.')
    setSaving(true)
    try {
      await api('money/make-po', 'POST', { expense_ids: picked.map((x) => x.id) })
      onDone()
    } catch (e) {
      setError((e as Error).message)
      setSaving(false)
    }
  }

  return (
    <Modal title="Create PO request" onClose={onClose} wide>
      <form onSubmit={create}>
        {!lines.length && <p className="muted">Every expense is already in a PO.</p>}
        {lines.length > 0 && (
          <>
            <div className="filters">
              <input type="search" placeholder="Search…" value={find} onChange={(e) => setFind(e.target.value)} />
              {filtered && (
                <button type="button" onClick={() => { setFrom(''); setTo(''); setFilters({}); setFind('') }}>Clear filters</button>
              )}
            </div>
            <label className="select-all">
              <input type="checkbox" checked={all} onChange={(e) => toggle(visible.map((x) => x.id), e.target.checked)} />
              Select all ({visible.length})
            </label>
            <div className="po-lines table-wrap">
              <table>
                <thead>
                  <tr>
                    <th />
                    <th><span className="headcell">Date<ColumnMenu label="Date" kind="date"
                      range={{ from, to, onFrom: setFrom, onTo: setTo }} /></span></th>
                    {COLUMNS.map(([field, label]) => <th key={field}><span className="headcell">{label}{menu(field, label)}</span></th>)}
                    <th className="num"><span className="headcell">Amount ₹{menu('amount', 'Amount')}</span></th>
                  </tr>
                </thead>
                <tbody>
                  {visible.slice(0, shown).map((x) => (
                    <tr key={x.id} onClick={(e) => { if (!(e.target as HTMLElement).closest('input')) toggle([x.id], !chosen.has(x.id)) }}>
                      <td><input type="checkbox" aria-label={`Tick ${showDate(x.date)} ${x.category} ${rupees(x.amount)}`}
                        checked={chosen.has(x.id)} onChange={(e) => toggle([x.id], e.target.checked)} /></td>
                      <td data-label="Date" className="date">{showDate(x.date)}</td>
                      {COLUMNS.map(([field, label]) => <td key={field} data-label={label}>{x[field]}</td>)}
                      <td data-label="Amount" className="num">{x.amount.toLocaleString('en-IN')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!visible.length && <p className="muted">No line matches the filters.</p>}
              {visible.length > shown && (
                <button type="button" onClick={() => setShown(shown + 100)}>Show more ({visible.length - shown} left)</button>
              )}
            </div>
            <p><b>{picked.length} of {lines.length} selected · {rupees(sum(picked))}</b>
              {hidden > 0 && <span className="muted"> ({hidden} hidden by the filter)</span>}</p>
            <p className="muted">The PO number is given automatically.</p>
          </>
        )}
        {error && <p className="error">{error}</p>}
        <div className="actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={saving || !lines.length}>{saving ? 'Saving…' : 'Create PO request'}</button>
        </div>
      </form>
    </Modal>
  )
}
