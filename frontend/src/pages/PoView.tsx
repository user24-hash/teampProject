import { useCallback, useEffect, useRef, useState } from 'react'
import { sum } from '../advances'
import { api, Row, rupees, showDate } from '../api'
import DateBox from '../DateBox'
import FieldFilters from '../FieldFilters'
import GroupedExpenses from '../GroupedExpenses'
import RecordForm from '../RecordForm'
import { SCREENS } from '../screens'

/** The heading on paper. The PO number is shown on screen only. */
const PRINT_NAME = 'Logistic PO Request'

/** One PO with its expense lines and bill photos, laid out for printing. Address: #/po/<number>. */
export default function PoView() {
  const id = Number(window.location.hash.split('/')[2])
  const [data, setData] = useState<{ entries: Row[]; expenses: Row[]; bills: Row[]; headers: Row[]; vehicles: Row[]; drivers: Row[] } | null>(null)
  const [editing, setEditing] = useState<Row | null>(null)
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

  const back = <a className="button" href="#/money">← Back to Money</a>
  if (error) return <p className="error">{error}</p>
  if (!data) return <p className="muted">Loading…</p>
  const { entries, expenses, bills, headers, vehicles, drivers } = data
  const po = entries.find((e) => e.id === id && e.kind === 'PO')
  if (!po) return <><p>This PO no longer exists.</p>{back}</>
  const all = expenses.filter((x) => x.po_id === id)
  const lines = all.filter((x) => (!from || x.date >= from) && (!to || x.date <= to)
    && Object.entries(filters).every(([name, v]) => !v || String(x[name]) === v))
  const filtered = Boolean(from || to || Object.values(filters).some(Boolean))

  const billsOf = (line: Row) => bills.filter((b) => b.expense_id === line.id)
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
      if (done.po_removed) window.location.hash = '#/money'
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
      if (onlyLine) window.location.hash = '#/money'
      else await load()
    } catch (err) {
      window.alert((err as Error).message)
      load()
    }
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
            <label>From <DateBox value={from} onChange={setFrom} /></label>
            <label>To <DateBox value={to} onChange={setTo} /></label>
            <FieldFilters fields={SCREENS.expenses.fields} rows={all} values={filters} onChange={setFilters} />
            {filtered && <button onClick={() => { setFrom(''); setTo(''); setFilters({}) }}>Clear filters</button>}
            <span className="muted">{lines.length} rows</span>
          </div>
          {lines.length ? <GroupedExpenses lines={lines} headers={headers} hasBill={(x) => billsOf(x).length > 0}
            actions={(x) => (
              <>
                <button onClick={() => setEditing(x)}>Edit</button>
                <button onClick={() => removeLine(x)}>Remove</button>
                <button className="danger" onClick={() => deleteLine(x)}>Delete</button>
              </>
            )} />
            : <p className="muted">No line matches the filters.</p>}
        </>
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
            {' '}· {showDate(line.date)} · {line.category} · {line.paid_to} · <b>{rupees(line.amount)}</b>
          </figcaption>
          <img src={`/api/bills/${bill.id}/image`} alt={`Bill for ${line.category} ${rupees(line.amount)}`} />
        </figure>
      ))}
    </div>
  )
}
