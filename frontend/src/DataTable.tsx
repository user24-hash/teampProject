import { useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import AdvancePanel from './AdvancePanel'
import { advanceUse, sum } from './advances'
import { api, Row, rupees, showDate, showTime, todayIso } from './api'
import BillsDialog from './BillsDialog'
import ColumnMenu, { Choice } from './ColumnMenu'
import { demoWarnings } from './demos'
import EntryHistory from './EntryHistory'
import GroupedExpenses from './GroupedExpenses'
import MakePO from './MakePO'
import TripExpenses from './TripExpenses'
import { FUEL_RULE, fuelFigures, fuelLines } from './fuelSummary'
import MessageDialog, { DemoMessages } from './MessageDialog'
import Modal from './Modal'
import RecordForm from './RecordForm'
import { Field, Screen } from './screens'
import useDelayed from './useDelayed'

export default function DataTable({ screen, onChanged, sub, view: forcedView, onView, initialFilters }:
  { screen: Screen; onChanged?: () => void; sub?: boolean
    /** the Expenses / Advances choice, when the page around it makes it */
    view?: 'expenses' | 'advances'; onView?: (view: 'expenses' | 'advances') => void
    initialFilters?: Record<string, string> }) {
  const isTrip = screen.endpoint === 'trips'
  const isExpense = screen.endpoint === 'expenses'
  const isDemo = screen.endpoint === 'demo-sessions'
  const isRegister = screen.endpoint === 'vehicle-register'
  const hasStatus = isTrip || isDemo
  const [rows, setRows] = useState<Row[]>([])
  const [vehicles, setVehicles] = useState<Row[]>([])
  const [drivers, setDrivers] = useState<Row[]>([])
  const [entries, setEntries] = useState<Row[]>([])
  // Every expense, whatever the search shows: used for the advances box and the PO list.
  const [everyExpense, setEveryExpense] = useState<Row[]>([])
  // Every row of this screen, whatever the filters say: the column menus list their values from it.
  const [allRows, setAllRows] = useState<Row[]>([])
  const [balance, setBalance] = useState<number | null>(null)
  const [makingPO, setMakingPO] = useState(false)
  const [bills, setBills] = useState<Row[]>([])
  const [billsOf, setBillsOf] = useState<Row | null>(null)
  const [categories, setCategories] = useState<Row[]>([])
  // Every demo, guest trip and attendance mark, whatever the search shows: for the warnings and the message.
  const [bookings, setBookings] = useState<{ demos: Row[]; marks: Row[] }>({ demos: [], marks: [] })
  const [historyOf, setHistoryOf] = useState<number | null>(null)
  // trip id -> {litres, rupees, count, label}: the expenses linked to each Vehicle Register trip
  const [tripTotals, setTripTotals] = useState<Record<string, Row>>({})
  const [tripOpen, setTripOpen] = useState<{ trip: Row; start: 'add' | 'list' } | null>(null)
  const [ownView, setOwnView] = useState<'expenses' | 'advances'>('expenses')
  const view = forcedView ?? ownView
  const setView = onView ?? setOwnView
  const [q, setQ] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [filters, setFilters] = useState<Record<string, string>>(initialFilters ?? {})
  const [sort, setSort] = useState<{ name: string; down: boolean }>(
    // Money lists start with the newest; trips with the earliest.
    { name: screen.dateFilter ? 'date' : 'id', down: Boolean(screen.dateFilter) && !isTrip })
  const [editing, setEditing] = useState<Row | 'new' | null>(null)
  const [message, setMessage] = useState<Row | null>(null)
  // id -> amount, kept even when a search hides the row
  const [picked, setPicked] = useState<Map<number, number>>(new Map())
  const [shown, setShown] = useState(100) // rows drawn; totals and ticks cover every row
  const search = useDelayed(q)
  const latest = useRef(0)
  const [error, setError] = useState('')

  // The same query drives the list and the download.
  const query = new URLSearchParams(
    Object.entries({ ...screen.fixed, ...filters, q: search, from, to }).filter(([, v]) => v) as [string, string][],
  ).toString()

  const load = useCallback(async () => {
    // Replies can arrive out of order; only the newest request may update the screen.
    const request = ++latest.current
    try {
      const [list, v, d, e, every, money, photos, booked, kinds, whole, totals] = await Promise.all([
        api<Row[]>(`${screen.endpoint}?${query}`),
        api<Row[]>('vehicles'),
        api<Row[]>('drivers'),
        isExpense ? api<Row[]>('money-entries') : Promise.resolve([] as Row[]),
        isExpense ? api<Row[]>('expenses') : Promise.resolve([] as Row[]),
        isExpense ? api<{ balance: number }>('money/balance') : Promise.resolve(null),
        isExpense ? api<Row[]>('bills') : Promise.resolve([] as Row[]),
        isDemo ? Promise.all(['demo-sessions', 'attendance'].map((name) => api<Row[]>(name))) : Promise.resolve([[], []] as Row[][]),
        isExpense ? api<Row[]>('expense-categories') : Promise.resolve([] as Row[]),
        isExpense ? Promise.resolve([] as Row[]) : api<Row[]>(`${screen.endpoint}?${new URLSearchParams(screen.fixed)}`),
        isExpense || isRegister ? api<Record<string, Row>>('fuel/trip-totals') : Promise.resolve({} as Record<string, Row>),
      ])
      if (request !== latest.current) return
      setRows(list)
      setVehicles(v)
      setDrivers(d)
      setEntries(e)
      setEveryExpense(every)
      setBalance(money && money.balance)
      setBills(photos)
      setCategories(kinds)
      setAllRows(whole)
      setTripTotals(totals)
      setBookings({ demos: booked[0], marks: booked[1] })
      // Ticks follow the saved data: amounts are refreshed and deleted lines drop out.
      if (isExpense) setPicked((old) => new Map(every.filter((r) => old.has(r.id)).map((r) => [r.id, r.amount])))
      setError('')
    } catch (err) {
      if (request === latest.current) setError((err as Error).message)
    }
  }, [screen.endpoint, query, isExpense, isDemo, isRegister])

  useEffect(() => { load() }, [load])
  useEffect(() => { setShown(100) }, [query, sort])
  // After a save, reload with the search and filters as they are by then, not as they were when it started.
  const current = useRef(load)
  current.current = load
  const refresh = () => current.current()

  const changed = () => { refresh(); onChanged?.() }
  const advances = advanceUse(entries, everyExpense)

  function display(row: Row, f: Field): string {
    const v = row[f.name]
    if (f.type === 'vehicle') return vehicles.find((x) => x.id === v)?.vehicle_no ?? ''
    if (f.type === 'driver') return row.rider_name || (drivers.find((x) => x.id === v)?.name ?? '')  // a 2W's typed name
    if (f.type === 'trip') return v ? tripTotals[String(v)]?.label ?? 'a trip' : ''
    if (f.type === 'date') return showDate(v)
    if (f.type === 'time') return showTime(v)
    if (f.type === 'bool') return v ? 'Yes' : 'No'
    if (f.type === 'number') return typeof v === 'number' ? v.toLocaleString('en-IN') : ''
    return v ?? ''
  }

  /** What a column's menu offers to pick: the values in use, as they read on screen. */
  function choicesOf(f: Field): Choice[] | undefined {
    if (f.type === 'bool') return [{ value: 'True', label: 'Yes' }, { value: 'False', label: 'No' }]
    if (f.type === 'category') return categories.map((c) => ({ value: c.name as string, label: c.name as string }))
    if (f.type === 'select' && f.options) return f.options.filter(Boolean).map((o) => ({ value: o, label: o }))
    const used = [...new Set((isExpense ? everyExpense : allRows).map((r) => r[f.name]).filter((v) => v !== null && v !== undefined && v !== ''))]
    const picked = filters[f.name]
    if (picked && !used.some((v) => String(v) === picked)) used.push(picked) // still shown after its last row is gone
    return used.map((v) => ({ value: String(v), label: String(display({ [f.name]: v }, f)) }))
      .sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }))
  }
  const poChoices: Choice[] = [{ value: 'None', label: 'Not billed' },
    ...entries.filter((e) => e.kind === 'PO').map((e) => ({ value: String(e.id), label: `${e.po_no || 'without a number'} · ${showDate(e.date)}` }))]

  const columns = screen.fields.filter((f) => f.list !== false)
  const sorted = [...rows].sort((a, b) => {
    const field = columns.find((f) => f.name === sort.name)
    const pick = (r: Row) => (field && ['vehicle', 'driver'].includes(field.type ?? '') ? display(r, field) : r[sort.name])
    let x = pick(a), y = pick(b)
    // Demos of one day read from morning to evening, whichever way the dates are sorted.
    if (isDemo && sort.name === 'date' && x === y) return a.start_time.localeCompare(b.start_time)
    // Rows on the same date are ordered by time, or by when they were entered.
    if (sort.name === 'date' && x === y) [x, y] = isTrip ? [a.time, b.time] : [a.id, b.id]
    const empty = (v: unknown) => v === null || v === undefined || v === ''
    if (empty(x) || empty(y)) return Number(empty(x)) - Number(empty(y)) // blanks last
    const order = typeof x === 'number' ? x - (y as number) : String(x).localeCompare(String(y), undefined, { numeric: true })
    return sort.down ? -order : order
  })

  const poName = (row: Row) => entries.find((e) => e.id === row.po_id)?.po_no || 'without a number'

  async function remove(row: Row) {
    let effect = screen.endpoint !== 'money-entries' ? ''
      : row.kind === 'PO' ? '\nIts expense lines will become unbilled again.'
      : '\nExpenses paid from it will move to another advance.'
    if (row.po_id) {
      effect = everyExpense.filter((x) => x.po_id === row.po_id).length === 1
        ? `\nIt is the only line in PO ${poName(row)}. That PO will be removed.`
        : `\nIt is in PO ${poName(row)}. That PO will be reduced by ${rupees(row.amount)}.`
    }
    const photos = isExpense ? bills.filter((b) => b.expense_id === row.id).length : 0
    const lost = photos ? `\nIts ${photos} bill photo(s) will be deleted for good.` : ''
    if (!window.confirm(`Delete this ${screen.singular}?${effect}${lost}\nThe history keeps a copy${photos ? ' of the entry, not of the photos' : ''}.`)) return
    try {
      await api(`${screen.endpoint}/${row.id}?rev=${row.rev}`, 'DELETE')
      pick([row], false)
      changed()
    } catch (err) {
      window.alert((err as Error).message)
      refresh()
    }
  }

  async function toggleStatus(row: Row) {
    const status = row.status === 'Done' ? 'Pending' : 'Done'
    if (!window.confirm(`Mark ${row.guest_name ?? row.location} as ${status}?`)) return
    try {
      await api(`${screen.endpoint}/${row.id}/status`, 'PATCH', { status })
      changed()
    } catch (err) {
      window.alert((err as Error).message)
    }
  }

  const pick = (list: Row[], on: boolean) =>
    setPicked((old) => {
      const next = new Map(old)
      for (const r of list) {
        if (on) next.set(r.id, r.amount)
        else next.delete(r.id)
      }
      return next
    })

  const listed = new Set(rows.map((r) => r.id))
  const hidden = [...picked.keys()].filter((id) => !listed.has(id)).length

  function saved(row: Row) {
    setEditing(null)
    changed()
    if (isTrip && row.vehicle_id && row.driver_id && row.status === 'Pending') setMessage(row)
  }

  const unbilled = everyExpense.filter((r) => !r.po_id)
  const forPO = unbilled.filter((r) => picked.has(r.id))
  const Heading = sub ? 'h2' : 'h1'
  const hasTotals = columns.some((f) => f.total)

  const showAdvances = isExpense && view === 'advances'
  const filtered = Boolean(q || from || to || Object.values(filters).some(Boolean))

  // The printed sheet is drawn only while printing, from the Print button or from the browser's own Print.
  const [printing, setPrinting] = useState(false)
  useEffect(() => {
    if (!isExpense) return
    const start = () => flushSync(() => setPrinting(true))
    const end = () => setPrinting(false)
    window.addEventListener('beforeprint', start)
    window.addEventListener('afterprint', end)
    return () => {
      window.removeEventListener('beforeprint', start)
      window.removeEventListener('afterprint', end)
    }
  }, [isExpense])

  return (
    <section>
      {isExpense && !forcedView && (
        <div className="tabs switch-view" role="group" aria-label="Choose screen">
          <button aria-pressed={!showAdvances} className={showAdvances ? '' : 'primary'} onClick={() => setView('expenses')}>Expenses</button>
          <button aria-pressed={showAdvances} className={showAdvances ? 'primary' : ''} onClick={() => setView('advances')}>Advances</button>
          {balance !== null && <span>Balance in hand: <b className={balance < 0 ? 'bad' : ''}>{rupees(balance)}</b></span>}
        </div>
      )}
      {showAdvances && (
        <AdvancePanel advances={advances} onChanged={changed}
          onShow={(paid) => { setQ(''); setFrom(''); setTo(''); setFilters({ paid_from: paid }); setView('expenses') }} />
      )}
      {!showAdvances && printing && (
        <div className="print-sheet">
          <h1>Logistic PO Request</h1>
          <p>
            Date: <b>{showDate(todayIso())}</b> · Total: <b>{rupees(sum(rows))}</b>
            {(from || to) && <> · Expenses{from && <> from {showDate(from)}</>}{to && <> up to {showDate(to)}</>}</>}
          </p>
          <GroupedExpenses lines={rows} headers={categories} />
        </div>
      )}
      {!showAdvances && (
      <div className={isExpense ? 'screen-only' : undefined}>
      <div className="toolbar">
        <Heading className="title">{screen.title}</Heading>
        <button className="primary" onClick={() => setEditing('new')}>+ Add {screen.singular}</button>
        <a className="button excel" href={`/api/${screen.endpoint}/export.xlsx?${query}`}>⬇ Export to Excel</a>
        {isExpense && (
          <>
            <button disabled={!rows.length} onClick={() => window.print()}>Print expenses</button>
            <button onClick={() => setMakingPO(true)}>
              Create PO request{forPO.length ? ` (${forPO.length} lines, ${rupees(sum(forPO))})` : ''}
            </button>
            {picked.size > 0 && <button onClick={() => setPicked(new Map())}>Clear ticks</button>}
            {hidden > 0 && <span className="muted">{hidden} ticked line(s) hidden by search</span>}
          </>
        )}
      </div>
      <div className="filters">
        <input type="search" placeholder="Search…" aria-label={`Search ${screen.title}`} value={q} onChange={(e) => setQ(e.target.value)} />
        {filtered && <button onClick={() => { setQ(''); setFrom(''); setTo(''); setFilters({}) }}>Clear all filters</button>}
        {!filtered && <span className="muted">Use ▾ on a column heading to sort or filter it.</span>}
        {filters.paid_from && <button onClick={() => setFilters({ ...filters, paid_from: '' })}>Showing one advance · show all</button>}
        <span className="muted">{rows.length} rows</span>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="table-wrap">
        <table className={isExpense ? 'expense-list' : undefined}>
          <thead>
            <tr>
              {isExpense && (
                <th>
                  <input type="checkbox" aria-label="Select all rows" title="Select all rows"
                    checked={rows.length > 0 && rows.every((r) => picked.has(r.id))}
                    onChange={(e) => pick(rows, e.target.checked)} />
                  <span className="phone-only"> All</span>
                </th>
              )}
              {columns.map((f) => (
                <th key={f.name} className={f.type === 'number' ? 'num' : ''}>
                  <span className="headcell">
                    <button className="sort" onClick={() => setSort({ name: f.name, down: sort.name === f.name && !sort.down })}>
                      {f.short ?? f.label}{sort.name === f.name ? (sort.down ? ' ▼' : ' ▲') : ''}
                    </button>
                    <ColumnMenu label={f.label} kind={f.type === 'number' ? 'number' : f.type === 'date' ? 'date' : 'text'}
                      choices={screen.dateFilter && f.name === 'date' ? undefined : choicesOf(f)}
                      value={filters[f.name] ?? ''} onPick={(v) => setFilters({ ...filters, [f.name]: v })}
                      range={screen.dateFilter && f.name === 'date' ? { from, to, onFrom: setFrom, onTo: setTo } : undefined}
                      sort={{ dir: sort.name === f.name ? (sort.down ? 'down' : 'up') : '', onSort: (down) => setSort({ name: f.name, down }) }} />
                  </span>
                </th>
              ))}
              {isRegister && <><th className="num">Fuel filled (L)</th><th className="num">Expenses ₹</th><th>Fuel on this trip</th></>}
              {isExpense && (
                <th>
                  <span className="headcell">PO
                    <ColumnMenu label="PO" choices={poChoices} value={filters.po_id ?? ''} onPick={(v) => setFilters({ ...filters, po_id: v })} />
                  </span>
                </th>
              )}
              <th className="actions-col">Action</th>
            </tr>
          </thead>
          <tbody>
            {sorted.slice(0, shown).map((row) => {
              const noCar = row.status === 'Pending' && ((isTrip && row.needs_car && !row.vehicle_id) || (isDemo && !row.vehicle_id))
              const noDriver = isDemo && row.status === 'Pending' && !row.driver_id
              const warnings = isDemo ? demoWarnings(row, bookings.marks, drivers) : []
              const billed = isExpense && row.po_id
              const stillOut = screen.endpoint === 'vehicle-register' && !row.time_in
              return (
                <tr key={row.id} className={noCar || noDriver || stillOut || warnings.length ? 'warn' : ''}>
                  {isExpense && (
                    <td>
                      <label className="tick">
                        <input type="checkbox" aria-label="Select row" checked={picked.has(row.id)}
                          onChange={(e) => pick([row], e.target.checked)} />
                        <span className="phone-only"> Select</span>
                      </label>
                    </td>
                  )}
                  {columns.map((f) => (
                    <td key={f.name} data-label={f.label} className={f.type === 'number' ? 'num' : f.type === 'date' ? 'date' : ''}>
                      {hasStatus && f.name === 'status' ? (
                        <button className={`chip ${row.status}`} title="Click to mark done or pending"
                          disabled={row.status === 'Cancelled'} onClick={() => toggleStatus(row)}>{row.status}</button>
                      ) : noCar && f.name === 'vehicle_id' ? <b className="bad">No car</b>
                        : noDriver && f.name === 'driver_id' ? <b className="bad">No driver</b>
                        : stillOut && f.name === 'time_in' ? <b className="bad">Not returned</b> : display(row, f)}
                      {f.name === 'location' && warnings.map((w) => <div key={w} className="bad">{w}</div>)}
                    </td>
                  ))}
                  {isExpense && <td data-label="PO">{billed ? poName(row) : <span className="muted">Not billed</span>}</td>}
                  {isRegister && (['litres', 'rupees'] as const).map((k) => (
                    <td key={k} data-label={k === 'litres' ? 'Fuel filled (L)' : 'Expenses ₹'} className="num">
                      {tripTotals[row.id]?.count ? (
                        <button className="link" title="Show the expenses of this trip" onClick={() => setTripOpen({ trip: row, start: 'list' })}>
                          {Number(tripTotals[row.id][k]).toLocaleString('en-IN')}
                        </button>
                      ) : ''}
                    </td>
                  ))}
                  {isRegister && (() => {
                    // Expected needs only the km and the vehicle's expected km/L; fuel used needs the opening and closing fuel.
                    const t = tripTotals[row.id]
                    const vehicle = vehicles.find((v) => v.id === row.vehicle_id)
                    const trip = { openingKm: row.opening_km, closingKm: row.closing_km, openingFuel: row.opening_fuel,
                      refuels: t?.litres ?? 0, closingFuel: row.closing_fuel, expectedKmpl: vehicle?.expected_kmpl }
                    const lines = fuelLines(trip)
                    const over = lines.length > 0 && fuelFigures(trip).over
                    return (
                      <td data-label="Fuel on this trip" className={`fuel-lines ${over ? 'bad' : ''}`}
                        title={lines.length ? FUEL_RULE : undefined}>
                        {lines.map((line) => <div key={line}>{line}</div>)}
                      </td>
                    )
                  })()}
                  <td className="row-actions">
                    {isTrip && <button onClick={() => setMessage(row)}>Message</button>}
                    {isDemo && (
                      <button disabled={!row.driver_id} title={row.driver_id ? '' : 'Assign a driver first'} onClick={() => setMessage(row)}>Message</button>
                    )}
                    {isExpense && (
                      <button onClick={() => setBillsOf(row)}>Bills{bills.some((b) => b.expense_id === row.id) ? ` (${bills.filter((b) => b.expense_id === row.id).length})` : ''}</button>
                    )}
                    {row.kind === 'PO' && <button onClick={() => { window.location.hash = `#/po/${row.id}` }}>View</button>}
                    {isRegister && <button onClick={() => setTripOpen({ trip: row, start: 'add' })}>+ Expense</button>}
                    <button onClick={() => setEditing(row)}>Edit</button>
                    <button onClick={() => setHistoryOf(row.id)}>History</button>
                    <button className="danger" onClick={() => remove(row)}>Delete</button>
                  </td>
                </tr>
              )
            })}
            {!rows.length && <tr><td colSpan={columns.length + 6} className="muted">Nothing here yet.</td></tr>}
          </tbody>
          {hasTotals && rows.length > 0 && (
            <tfoot>
              <tr>
                {isExpense && <td></td>}
                {columns.map((f, i) => (
                  <td key={f.name} data-label={f.total ? f.label : undefined} className={f.type === 'number' ? 'num' : ''}>
                    {f.total ? (Math.round(rows.reduce((s, r) => s + (r[f.name] || 0), 0) * 100) / 100).toLocaleString('en-IN') : i === 0 ? 'Total' : ''}
                  </td>
                ))}
                {isExpense && <td></td>}
                {isRegister && <><td></td><td></td><td></td></>}
                <td></td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
      {rows.length > shown && (
        <p><button onClick={() => setShown(shown + 100)}>Show more</button> <span className="muted">Showing {shown} of {rows.length} rows</span></p>
      )}
      </div>
      )}
      {editing && (
        <RecordForm screen={screen} row={editing === 'new' ? null : editing}
          note={editing !== 'new' && editing.po_id
            ? `This line is in PO ${poName(editing)}. If you change the amount, the PO total changes with it.` : undefined} rows={rows} vehicles={vehicles}
          drivers={drivers} categories={categories} onClose={() => { setEditing(null); refresh() }} onSaved={saved} />
      )}
      {makingPO && (
        <MakePO lines={[...unbilled].sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id)} ticked={[...picked.keys()]}
          onClose={() => { setMakingPO(false); refresh() }}
          onDone={() => { setMakingPO(false); setPicked(new Map()); changed() }} />
      )}
      {billsOf && (
        <BillsDialog expense={billsOf} bills={bills.filter((b) => b.expense_id === billsOf.id)}
          onChanged={refresh} onClose={() => setBillsOf(null)} />
      )}
      {tripOpen && (
        <TripExpenses trip={tripOpen.trip} start={tripOpen.start} vehicles={vehicles} drivers={drivers}
          onClose={() => { setTripOpen(null); refresh() }} />
      )}
      {historyOf !== null && <EntryHistory resource={screen.endpoint} id={historyOf} onClose={() => setHistoryOf(null)} />}
      {message && isDemo && (
        <Modal title="Demo messages" onClose={() => setMessage(null)}>
          <DemoMessages demo={message} vehicles={vehicles} drivers={drivers} />
          <p className="muted">You can edit the text before sending. The app does not send anything by itself.</p>
        </Modal>
      )}
      {message && !isDemo && (
        <MessageDialog trip={message} vehicle={vehicles.find((v) => v.id === message.vehicle_id)}
          driver={drivers.find((d) => d.id === message.driver_id)} onClose={() => setMessage(null)} />
      )}
    </section>
  )
}
