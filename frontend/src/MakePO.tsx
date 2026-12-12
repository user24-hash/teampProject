import { FormEvent, useState } from 'react'
import { sum } from './advances'
import { api, Row, rupees, showDate } from './api'
import Modal from './Modal'

/** Every expense not yet in a PO, with a tick for each and "Select all". */
export default function MakePO({ lines, ticked, onClose, onDone }:
  { lines: Row[]; ticked: number[]; onClose: () => void; onDone: () => void }) {
  const [chosen, setChosen] = useState(() => new Set(ticked))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [shown, setShown] = useState(100)
  const picked = lines.filter((x) => chosen.has(x.id))
  const all = lines.length > 0 && picked.length === lines.length

  const toggle = (id: number, on: boolean) =>
    setChosen((old) => {
      const next = new Set(old)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })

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
    <Modal title="Create PO request" onClose={onClose}>
      <form onSubmit={create}>
        {!lines.length && <p className="muted">Every expense is already in a PO.</p>}
        {lines.length > 0 && (
          <>
            <label className="select-all">
              <input type="checkbox" checked={all}
                onChange={(e) => setChosen(new Set(e.target.checked ? lines.map((x) => x.id) : []))} />
              Select all ({lines.length})
            </label>
            <div className="po-lines">
              {lines.slice(0, shown).map((x) => (
                <label key={x.id}>
                  <input type="checkbox" checked={chosen.has(x.id)} onChange={(e) => toggle(x.id, e.target.checked)} />
                  <span>{showDate(x.date)} · {x.category}{x.vehicle_no && ` · ${x.vehicle_no}`}{x.paid_to && ` · ${x.paid_to}`}{x.particulars && ` · ${x.particulars}`}</span>
                  <b>{rupees(x.amount)}</b>
                </label>
              ))}
              {lines.length > shown && (
                <button type="button" onClick={() => setShown(shown + 100)}>Show more ({lines.length - shown} left)</button>
              )}
            </div>
            <p><b>{picked.length} of {lines.length} selected · {rupees(sum(picked))}</b></p>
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
