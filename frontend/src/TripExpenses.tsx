import { useCallback, useEffect, useState } from 'react'
import { api, Row, rupees, showDate } from './api'
import BillsDialog from './BillsDialog'
import Modal from './Modal'
import RecordForm from './RecordForm'
import { SCREENS } from './screens'

const FUEL = ['Diesel', 'Petrol', 'CNG']

/**
 * The expenses of one Vehicle Register trip. start "add": opens straight on a new expense for the trip
 * (after a fuel bill is saved, its Bills window opens), and closes when that is done.
 */
export default function TripExpenses({ trip, vehicles, drivers, start, onClose }:
  { trip: Row; vehicles: Row[]; drivers: Row[]; start: 'add' | 'list'; onClose: () => void }) {
  const [lines, setLines] = useState<Row[]>([])
  const [bills, setBills] = useState<Row[]>([])
  const [categories, setCategories] = useState<Row[]>([])
  const [editing, setEditing] = useState<Row | 'new' | null>(start === 'add' ? 'new' : null)
  const [billsOf, setBillsOf] = useState<Row | null>(null)
  const [error, setError] = useState('')
  const vehicle = vehicles.find((v) => v.id === trip.vehicle_id)

  const load = useCallback(() =>
    Promise.all([api<Row[]>(`expenses?trip_id=${trip.id}`), api<Row[]>('bills'), api<Row[]>('expense-categories')])
      .then(([found, photos, kinds]) => { setLines(found); setBills(photos); setCategories(kinds); setError('') })
      .catch((e) => setError(e.message)), [trip.id])
  useEffect(() => { load() }, [load])

  const done = () => (start === 'add' ? onClose() : load())
  const preset = { date: trip.date, wheels: vehicle?.wheels ?? '', vehicle_no: vehicle?.vehicle_no ?? '', category: 'Diesel',
    trip_id: String(trip.id), department: vehicle?.department ?? '' }
  const title = `Expenses of the trip: ${showDate(trip.date)} · ${trip.person_name} · ${vehicle?.vehicle_no ?? ''}`

  return (
    <>
      {start === 'list' && !editing && !billsOf && (
        <Modal title={title} onClose={onClose}>
          {error && <p className="error">{error}</p>}
          {!lines.length && <p className="muted">No expense is linked to this trip yet.</p>}
          {lines.length > 0 && (
            <table className="log trip-expenses">
              <thead><tr><th>Date</th><th>Header</th><th className="num">Qty</th><th className="num">Amount ₹</th><th>Paid to</th><th /></tr></thead>
              <tbody>
                {lines.map((x) => (
                  <tr key={x.id}>
                    <td data-label="Date">{showDate(x.date)}</td><td data-label="Header">{x.category}</td>
                    <td data-label="Qty" className="num">{x.qty ?? ''}</td>
                    <td data-label="Amount ₹" className="num">{x.amount.toLocaleString('en-IN')}</td>
                    <td data-label="Paid to">{x.paid_to}</td>
                    <td className="row-actions">
                      <button onClick={() => setBillsOf(x)}>Bills{bills.some((b) => b.expense_id === x.id) ? ` (${bills.filter((b) => b.expense_id === x.id).length})` : ''}</button>
                      <button onClick={() => setEditing(x)}>Edit</button>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot><tr><td colSpan={3}>Total</td><td className="num">{rupees(lines.reduce((s, x) => s + x.amount, 0))}</td><td colSpan={2} /></tr></tfoot>
            </table>
          )}
          <div className="actions">
            <button onClick={() => setEditing('new')}>+ Add expense</button>
            <button className="primary" onClick={onClose}>Close</button>
          </div>
        </Modal>
      )}
      {editing && (
        <RecordForm screen={SCREENS.expenses} row={editing === 'new' ? null : editing} preset={editing === 'new' ? preset : undefined}
          note={editing === 'new' ? `For the trip of ${showDate(trip.date)}, ${trip.person_name}. It is saved in Expenses as usual.` : undefined}
          rows={lines} vehicles={vehicles} drivers={drivers} categories={categories}
          onClose={() => { setEditing(null); if (start === 'add') onClose() }}
          onSaved={(saved) => {
            setEditing(null)
            if (FUEL.includes(saved.category)) setBillsOf(saved) // a pump bill usually has a photo
            else done()
          }} />
      )}
      {billsOf && (
        <BillsDialog expense={billsOf} bills={bills.filter((b) => b.expense_id === billsOf.id)}
          onChanged={load} onClose={() => { setBillsOf(null); done() }} />
      )}
    </>
  )
}
