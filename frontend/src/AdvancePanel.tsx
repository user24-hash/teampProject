import { useState } from 'react'
import { Advance } from './advances'
import { api, Row, rupees, showDate } from './api'
import EntryHistory from './EntryHistory'
import RecordForm from './RecordForm'
import { SCREENS } from './screens'

interface Props {
  advances: Advance[]
  onShow: (paidFrom: string) => void
  onChanged: () => void
}

export default function AdvancePanel({ advances, onShow, onChanged }: Props) {
  const [editing, setEditing] = useState<Row | 'new' | null>(null)
  const [historyOf, setHistoryOf] = useState<number | null>(null)
  async function remove(a: Advance) {
    const effect = a.count ? `\n${a.count} expense(s) paid from it will move to another advance.` : ''
    if (!window.confirm(`Delete the advance of ${rupees(a.amount)}?${effect}\nThe history keeps a copy.`)) return
    try {
      await api(`money-entries/${a.id}?rev=${a.rev}`, 'DELETE')
      onChanged()
    } catch (err) {
      window.alert((err as Error).message)
      onChanged()
    }
  }

  return (
    <>
      <div className="panel advances">
        <h2>Advances from Store</h2>
        <p>
          <button onClick={() => setEditing('new')}>+ Add advance</button>{' '}
        </p>
        <table className="log">
          <thead><tr><th>Advance date</th><th>Note</th><th className="num">Amount</th><th className="num">Used</th><th className="num">Left</th><th></th></tr></thead>
          <tbody>
            {advances.map((a) => (
              <tr key={a.id}>
                <td data-label="Date" className="date">{showDate(a.date)}</td>
                <td data-label="Note">{a.note}</td>
                <td data-label="Amount" className="num">{rupees(a.amount)}</td>
                <td data-label="Used" className="num">{rupees(a.used)}</td>
                <td data-label="Left" className="num"><b className={a.left < 0 ? 'bad' : ''}>{rupees(a.left)}</b></td>
                <td className="row-actions">
                  <button onClick={() => onShow(String(a.id))}>Show ({a.count})</button>
                  <button onClick={() => setEditing(a)}>Edit</button>
                  <button onClick={() => setHistoryOf(a.id)}>History</button>
                  <button className="danger" onClick={() => remove(a)}>Delete</button>
                </td>
              </tr>
            ))}
            {!advances.length && <tr><td colSpan={6} className="muted">No advance entered yet.</td></tr>}
          </tbody>
        </table>
        <p className="muted">
          Each expense is counted against the oldest advance that covers it, also before its PO is made. Old POs without
          expense lines are not counted. So the amounts left do not add up to the balance in hand.
        </p>
      </div>
      {historyOf !== null && <EntryHistory resource="money-entries" id={historyOf} onClose={() => setHistoryOf(null)} />}
      {editing && (
        <RecordForm screen={SCREENS.advance} row={editing === 'new' ? null : editing} rows={[]} vehicles={[]} drivers={[]}
          onClose={() => { setEditing(null); onChanged() }} onSaved={() => { setEditing(null); onChanged() }} />
      )}
    </>
  )
}
