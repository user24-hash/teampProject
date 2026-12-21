import { useCallback, useEffect, useRef, useState } from 'react'
import { sum } from '../advances'
import { api, Row, rupees, showDate } from '../api'
import AddToPo from '../AddToPo'
import ColumnMenu from '../ColumnMenu'
import GroupedExpenses, { serialNumbers } from '../GroupedExpenses'
import RecordForm from '../RecordForm'
import { SCREENS } from '../screens'

/** The heading on paper. The PO number is shown on screen only. */
const PRINT_NAME = 'Logistic PO Request'

/** One PO with its expense lines and bill photos, laid out for printing. Address: #/po/<number>. */
export default function PoView() {
  const id = Number(window.location.hash.split('/')[2])
  const [data, setData] = useState<{ entries: Row[]; expenses: Row[]; bills: Row[]; headers: Row[]; vehicles: Row[]; drivers: Row[] } | null>(null)
  const [editing, setEditing] = useState<Row | null>(null)
  const [adding, setAdding] = useState<'lines' | 'new' | null>(null)
  const [error, setError] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [filters, setFilters] = useState<Record<string, string>>({})
  const sheet = useRef<HTMLDivElement>(null)

  const load = useCallback(() =>
    Promise.all([api<Row[]>('money-entries'), api<Row[]>('expenses'), api<Row[]>('bills'), api<Row[]>('expense-categories'),
      api<Row[]>('vehicles'), api<Row[]>('drivers')])
      .then(([entries, expenses, bills, headers, vehicles, drivers]) => { setData({ entries, expenses, bills, headers, vehicles, drivers }); setError('') })
      .catch((err) => setError(err.message)), [])
  useEffect(() => { load() }, [load])

  const back = <a className="button" href="#/money/pos">← Back to POs</a>
  if (error) return <p className="error">{error}</p>
  if (!data) return <p className="muted">Loading…</p>
  const { entries, expenses, bills, headers, vehicles, drivers } = data
  const po = entries.find((e) => e.id === id && e.kind === 'PO')
  if (!po) return <><p>This PO no longer exists.</p>{back}</>
  const all = expenses.filter((x) => x.po_id === id)
  const lines = all.filter((x) => (!from || x.date >= from) && (!to || x.date <= to)
    && Object.entries(filters).every(([name, v]) => !v || String(x[name]) === v))
  const filtered = Boolean(from || to || Object.values(filters).some(Boolean))

  /** The ▾ menu of a column heading: its values in this PO to pick from, and a date range on the date. */
  const menu = (field: string, label: string) => {
    if (field === 'date') {
      return <ColumnMenu label={label} kind="date" range={{ from, to, onFrom: setFrom, onTo: setTo }} />
    }
    const date = field === 'bill_date'
    const used = [...new Set(all.map((x) => x[field]).filter((v) => v !== null && v !== undefined && v !== ''))]
    const picked = filters[field]
    if (picked && !used.some((v) => String(v) === picked)) used.push(picked)
    const choices = used.map((v) => ({ value: String(v), label: date ? showDate(String(v)) : typeof v === 'number' ? v.toLocaleString('en-IN') : String(v) }))
      .sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }))
    return <ColumnMenu label={label} kind={field === 'qty' || field === 'amount' ? 'number' : date ? 'date' : 'text'}
      choices={choices} value={filters[field] ?? ''} onPick={(v) => setFilters({ ...filters, [field]: v })} />
  }

  const billsOf = (line: Row) => bills.filter((b) => b.expense_id === line.id)
  const serial = serialNumbers(lines)  // the same numbers as the table above
  const photos = [...lines].sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id)
    .flatMap((line) => billsOf(line).map((bill) => ({ bill, line })))
  const name = `PO ${po.po_no || 'without a number'}`
  const onlyLine = all.length === 1

  /** Takes the line out of this PO; the expense stays and can go in another PO. */
  async function removeLine(line: Row) {
    const effect = onlyLine ? `It is the only line in ${name}, so the PO will be removed too.`
      : `${name} will be reduced by ${rupees(line.amount)}.`
    if (!window.confirm(`Remove this line from ${name}?
${effect}
The expense stays in Expenses as "Not billed".`)) return
    try {
      const done = await api<{ po_removed: boolean }>('money/remove-from-po', 'POST', { expense_id: line.id })
      if (done.po_removed) window.location.hash = '#/money/pos'
      else await load()
    } catch (err) {
      window.alert((err as Error).message)
      load()
    }
  }

  /** Deletes the expense for good (the history keeps a copy). */
  async function deleteLine(line: Row) {
    const photos = billsOf(line).length
    const effect = onlyLine ? `It is the only line in ${name}, so the PO will be removed too.`
      : `${name} will be reduced by ${rupees(line.amount)}.`
    const lost = photos ? `
Its ${photos} bill photo(s) will be deleted for good.` : ''
    if (!window.confirm(`Delete this expense?
${effect}${lost}
The history keeps a copy${photos ? ' of the entry, not of the photos' : ''}.`)) return
    try {
      await api(`expenses/${line.id}?rev=${line.rev}`, 'DELETE')
      if (onlyLine) window.location.hash = '#/money/pos'
      else await load()
    } catch (err) {
      window.alert((err as Error).message)
      load()
    }
  }
  /** A new expense is saved first, then put into this PO; if that second step fails it stays unbilled. */
  async function addNew(saved: Row) {
    setAdding(null)
    try {
      await api('money/add-to-po', 'POST', { po_id: id, expense_ids: [saved.id] })
    } catch (err) {
      window.alert(`The expense was saved but is not in ${name}: ${(err as Error).message}
It is in Expenses as "Not billed"; use “+ Add missing expense line” to add it.`)
    }
    load()
  }

  async function print(withBills: boolean) {
    sheet.current!.classList.toggle('no-bills', !withBills)
    if (withBills) {
      try {
        await Promise.all([...sheet.current!.querySelectorAll('img')].map((img) => img.decode()))
      } catch {
        window.alert('A bill photo did not load. Reload the page and try again.')
        return
      }
    }
    window.print()
  }

  return (
    <div className="po-view" ref={sheet}>
      <div className="tabs">
        {back}
        <button className="primary" onClick={() => print(false)}>Print PO</button>
        <button className="primary" disabled={!photos.length} onClick={() => print(true)}>Print PO with bills ({photos.length})</button>
        {all.length > 0 && (
          <>
            <button className="screen-only" onClick={() => setAdding('lines')}>+ Add missing expense line</button>
            <button className="screen-only" onClick={() => setAdding('new')}>+ New expense</button>
          </>
        )}
      </div>
      <h1 className="screen-only">{name}</h1>
      <h1 className="print-title">{PRINT_NAME}</h1>
      <p>
        Date: <b>{showDate(po.date)}</b> ·{' '}
        {filtered ? <>Filtered total: <b>{rupees(sum(lines))}</b> ({lines.length} of {all.length} lines; full total {rupees(po.amount)})</>
          : <>Total: <b>{rupees(po.amount)}</b></>}
        {po.note && <> · {po.note}</>}
      </p>
      {!all.length ? <p className="notice">No expense detail: this PO was typed in or imported without expense lines.</p> : (
        <>
          <div className="filters">
            {filtered ? <button onClick={() => { setFrom(''); setTo(''); setFilters({}) }}>Clear all filters</button>
              : <span className="muted">Use ▾ on a column heading to filter it.</span>}
            <span className="muted">{lines.length} rows</span>
          </div>
          {lines.length ? <GroupedExpenses lines={lines} headers={headers} hasBill={(x) => billsOf(x).length > 0} menu={menu}
            actions={(x) => (
              <>
                <button onClick={() => setEditing(x)}>Edit</button>
                <button onClick={() => removeLine(x)}>Remove</button>
                <button className="danger" onClick={() => deleteLine(x)}>Delete</button>
              </>
            )} />
            : <p className="muted">No line matches the filters.</p>}
          {lines.length > 0 && <ByDepartment lines={lines} />}
        </>
      )}
      {adding === 'lines' && (
        <AddToPo po={po} expenses={expenses} onClose={() => setAdding(null)} onDone={() => { setAdding(null); load() }} />
      )}
      {adding === 'new' && (
        <RecordForm screen={SCREENS.expenses} row={null} rows={expenses} vehicles={vehicles} drivers={drivers} categories={headers}
          note={`The new expense will be added to ${name}, and its total goes up with it.`}
          onClose={() => setAdding(null)} onSaved={addNew} />
      )}
      {editing && (
        <RecordForm screen={SCREENS.expenses} row={editing} rows={all} vehicles={vehicles} drivers={drivers} categories={headers}
          note={`This line is in ${name}. If you change the amount, the PO total changes with it.`}
          onClose={() => { setEditing(null); load() }} onSaved={() => { setEditing(null); load() }} />
      )}
      {photos.map(({ bill, line }) => (
        <figure className="po-bill" key={bill.id}>
          <figcaption>
            <span className="screen-only">{name}</span><span className="print-only">{PRINT_NAME}</span>
            {' '}· Sr. {serial.get(line.id)} · {showDate(line.date)} · {line.category} · {line.paid_to} · <b>{rupees(line.amount)}</b>
          </figcaption>
          <img src={`/api/bills/${bill.id}/image`} alt={`Bill for ${line.category} ${rupees(line.amount)}`} />
        </figure>
      ))}
    </div>
  )
}

/** One row per department (no header breakdown); the total equals the lines shown. */
function ByDepartment({ lines }: { lines: Row[] }) {
  const groups = new Map<string, Row[]>()
  for (const x of lines) {
    const k = String(x.department ?? '').trim().toUpperCase().split(/\s+/).join(' ')
    groups.set(k, [...(groups.get(k) ?? []), x])
  }
  const rows = [...groups.values()].sort((a, b) => sum(b) - sum(a))
  return (
    <>
      <h2>By department</h2>
      <table className="by-department">
        <thead><tr><th>Department</th><th className="num">Lines</th><th className="num">Amount</th></tr></thead>
        <tbody>
          {rows.map((own) => (
            <tr key={own[0].department || '-'}>
              <td data-label="Department">{own[0].department || '(not entered)'}</td>
              <td data-label="Lines" className="num">{own.length}</td>
              <td data-label="Amount" className="num">{rupees(sum(own))}</td>
            </tr>
          ))}
        </tbody>
        <tfoot><tr><td>Total</td><td className="num">{lines.length}</td><td className="num">{rupees(sum(lines))}</td></tr></tfoot>
      </table>
    </>
  )
}
