import { useMemo, useState } from 'react'
import { api, Row, rupees, showDate } from './api'
import Modal from './Modal'

/** Expenses that are in no PO yet, newest first, to tick and put into this PO. */
export default function AddToPo({ po, expenses, onClose, onDone }:
  { po: Row; expenses: Row[]; onClose: () => void; onDone: () => void }) {
  const [text, setText] = useState('')
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const unbilled = useMemo(
    () => expenses.filter((x) => x.po_id === null || x.po_id === undefined)
      .sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id),
    [expenses])
  const needle = text.trim().toLowerCase()
  const shown = needle
    ? unbilled.filter((x) => [showDate(x.date), x.category, x.paid_to, x.vehicle_no, x.remarks, x.amount].join(' ').toLowerCase().includes(needle))
    : unbilled
  const total = unbilled.filter((x) => picked.has(x.id)).reduce((t, x) => t + x.amount, 0)
  const toggle = (id: number) => setPicked((old) => {
    const next = new Set(old)
    if (!next.delete(id)) next.add(id)
    return next
  })

  async function add() {
    setSaving(true)
    setError('')
    try {
      await api('money/add-to-po', 'POST', { po_id: po.id, expense_ids: [...picked] })
      onDone()
    } catch (e) {
      setError((e as Error).message)
      setSaving(false)
    }
  }

  return (
    <Modal title={`Add expense lines to PO ${po.po_no}`} onClose={onClose}>
      {!unbilled.length ? <p className="muted">Every expense is already in a PO. Use “+ New expense” to enter one.</p> : (
        <>
          <p className="muted">Expenses not in any PO, newest first. Tick the ones to add.</p>
          <input type="search" placeholder="Search date, header, paid to, vehicle, amount…" aria-label="Search expenses"
            value={text} onChange={(e) => setText(e.target.value)} />
          <div className="table-wrap" style={{ maxHeight: '45vh', overflow: 'auto' }}>
            <table>
              <thead><tr><th /><th>Date</th><th>Header</th><th>Vehicle</th><th>Paid to</th><th className="num">Amount ₹</th></tr></thead>
              <tbody>
                {shown.map((x) => (
                  <tr key={x.id}>
                    <td><input type="checkbox" aria-label={`Add ${x.category} ${x.paid_to} ${x.amount}`} checked={picked.has(x.id)} onChange={() => toggle(x.id)} /></td>
                    <td data-label="Date" className="date">{showDate(x.date)}</td>
                    <td data-label="Header">{x.category}</td>
                    <td data-label="Vehicle">{x.vehicle_no}</td>
                    <td data-label="Paid to">{x.paid_to}</td>
                    <td data-label="Amount" className="num">{x.amount.toLocaleString('en-IN')}</td>
                  </tr>
                ))}
                {!shown.length && <tr><td colSpan={6} className="muted">Nothing matches “{text}”.</td></tr>}
              </tbody>
            </table>
          </div>
          <p>Ticked: <b>{picked.size}</b> · <b>{rupees(total)}</b>{picked.size > 0 && <> · PO becomes <b>{rupees(po.amount + total)}</b></>}</p>
        </>
      )}
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button type="button" onClick={onClose}>Cancel</button>
        <button type="button" className="primary" disabled={!picked.size || saving} onClick={add}>Add to PO</button>
      </div>
    </Modal>
  )
}
