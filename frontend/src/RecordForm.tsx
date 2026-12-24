import { FormEvent, useEffect, useRef, useState } from 'react'
import { api, Row, showDate } from './api'
import { Contact, nameOf, namesIn, phoneOf, phonesOf } from './contacts'
import DateBox from './DateBox'
import { hourBefore } from './demos'
import Modal from './Modal'
import TimeBox from './TimeBox'
import { Field, SCREENS, Screen } from './screens'
import VehiclePicker from './VehiclePicker'
import { FUEL_RULE, fuelLines } from './fuelSummary'

const FUEL = ['Diesel', 'Petrol', 'CNG'] // headers that can have "Tank filled to full"

interface Props {
  screen: Screen
  row: Row | null
  note?: string
  rows: Row[]
  vehicles: Row[]
  drivers: Row[]
  onClose: () => void
  onSaved: (saved: Row) => void
  categories?: Row[]
  /** values to start a new record with */
  preset?: Row
}

/** The number as the Vehicle Master keeps it: capitals, letters and digits only. */
const plain = (v: unknown) => String(v ?? '').toUpperCase().replace(/[^A-Z0-9]/g, '')

export default function RecordForm({ screen, row, note, rows, vehicles, drivers, onClose, onSaved, categories = [], preset }: Props) {
  const [initial] = useState<Row>(() =>
    Object.fromEntries(screen.fields.map((f) => {
      const value = row ? row[f.name] : (preset?.[f.name] ?? f.default)
      if (f.type === 'time' && value) return [f.name, String(value).slice(0, 5)]
      return [f.name, value ?? (f.type === 'bool' ? false : '')]
    })),
  )
  const [values, setValues] = useState<Row>(initial)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  // A vehicle registered from this form, before the list behind it has been reloaded.
  const [added, setAdded] = useState<Row[]>([])
  const [registering, setRegistering] = useState<{ field: Field; typed: string } | null>(null)
  const allVehicles = [...vehicles, ...added]
  // Names and phones typed before; and what this form filled in by itself (that may be replaced, what was typed may not).
  const [contacts, setContacts] = useState<Contact[]>([])
  const [departments, setDepartments] = useState<Row[]>([])
  const auto = useRef<Record<string, string>>({})
  // Vehicle Register: a new trip starts at the vehicle's last closing km and the fuel the app expects in the tank;
  // an edited trip needs the litres refuelled on it, for the comparison.
  const [lastKm, setLastKm] = useState('')
  const [lastFuel, setLastFuel] = useState('')
  const [refuels, setRefuels] = useState(0)
  const [fuelInfo, setFuelInfo] = useState<{ setup_needed: boolean; expected_kmpl: number | null } | null>(null)
  const pickedVehicle = screen.endpoint === 'vehicle-register' ? String(values.vehicle_id ?? '') : ''
  useEffect(() => {
    if (!pickedVehicle) { setLastFuel(''); setFuelInfo(null); return setLastKm('') }
    let latest = true
    api<{ last_km: number | null; open: boolean; last_fuel: number | null; fuel_date: string | null; fuel_estimate: number | null
      setup_needed: boolean; expected_kmpl: number | null; refuels: number }>(
      `fuel/last-km?vehicle_id=${pickedVehicle}${row ? `&trip_id=${row.id}` : ''}`).then((r) => {
      if (!latest) return
      setFuelInfo({ setup_needed: r.setup_needed, expected_kmpl: r.expected_kmpl })
      setRefuels(r.refuels)
      if (row) return
      setLastFuel(r.last_fuel === null ? '' : `Last closing fuel: ${r.last_fuel.toLocaleString('en-IN')} L on ${showDate(r.fuel_date)}`
        + (r.fuel_estimate !== null && r.fuel_estimate !== r.last_fuel ? `, with the bills since: about ${r.fuel_estimate.toLocaleString('en-IN')} L.` : '.'))
      setLastKm(r.open ? 'The last trip of this vehicle has no closing km yet. Fill it there first, or type the opening km.' : '')
      setValues((old) => {
        const next = { ...old }
        // only an empty box, or one this form filled in itself
        const free = (name: string) => old[name] === '' || old[name] === null || String(old[name]) === auto.current[name]
        if (free('opening_km')) { next.opening_km = r.last_km === null ? '' : String(r.last_km); auto.current.opening_km = next.opening_km }
        if ('opening_fuel' in old && free('opening_fuel')) {
          next.opening_fuel = r.fuel_estimate === null ? '' : String(r.fuel_estimate)
          auto.current.opening_fuel = next.opening_fuel
        }
        return next
      })
    }).catch(() => { /* typing the readings still works */ })
    return () => { latest = false }
  }, [pickedVehicle])
  useEffect(() => {
    if (screen.contacts) api<Contact[]>('contacts').then(setContacts).catch(() => { /* the form works without it */ })
    if (screen.fields.some((f) => f.name === 'department')) api<Row[]>('departments').then(setDepartments).catch(() => { /* the saved value still shows */ })
  }, [screen])

  // Expenses: the trips of the chosen vehicle on that date and the day before, for the Trip box.
  const hasTrip = screen.fields.some((f) => f.type === 'trip')
  const [trips, setTrips] = useState<{ id: number; label: string }[]>([])
  const listedNo = hasTrip ? allVehicles.find((v) => plain(v.vehicle_no) === plain(values.vehicle_no)) : undefined
  const fuelBill = FUEL.includes(String(values.category))
  // A fuel bill of a vehicle whose fuel is tracked must say whether it was filled during a trip.
  const mustSayTrip = Boolean(fuelBill && listedNo?.fuel_start_date && values.date && values.date >= listedNo.fuel_start_date)
  useEffect(() => {
    if (!hasTrip || !listedNo || !values.date) {
      setTrips([])
      if (hasTrip && values.trip_id && values.trip_id !== 'none') setValues((old) => ({ ...old, trip_id: '' }))
      return
    }
    let latest = true
    api<{ id: number; label: string }[]>(`fuel/trips?vehicle_no=${encodeURIComponent(String(listedNo.vehicle_no))}&date=${values.date}`)
      .then((found) => {
        if (!latest) return
        setTrips(found)
        // a new expense with only one trip then: that trip, unless something was chosen already
        setValues((old) => {
          const chosen = String(old.trip_id ?? '')
          if (chosen && chosen !== 'none' && !found.some((t) => String(t.id) === chosen)) return { ...old, trip_id: '' } // another vehicle or day
          return !row && chosen === '' && found.length === 1 ? { ...old, trip_id: String(found[0].id) } : old
        })
      })
      .catch(() => { /* the box stays empty */ })
    return () => { latest = false }
  }, [hasTrip, listedNo?.vehicle_no, values.date])

  // The fuel left after a trip is asked only for a vehicle whose fuel is tracked (from its fuel start date).
  const chosenVehicle = screen.endpoint === 'vehicle-register' ? allVehicles.find((v) => String(v.id) === String(values.vehicle_id)) : undefined
  const fuelTracked = Boolean(chosenVehicle?.fuel_start_date && !chosenVehicle?.no_fuel_tracking && values.date
    && values.date >= chosenVehicle.fuel_start_date)
  // A trip (new or edited) of a vehicle with no fuel set-up asks for it here; it is saved to the Vehicle Master with the trip.
  const setupNeeded = Boolean(chosenVehicle && fuelInfo?.setup_needed)
  const [setup, setSetup] = useState({ tank: '', expected: '', skip: false })
  const askFuel = fuelTracked || (setupNeeded && !setup.skip)
  const tank = (chosenVehicle?.tank_litres as number | undefined) ?? (setupNeeded && setup.tank ? Number(setup.tank) : undefined)
  const expectedKmpl = setupNeeded ? Number(setup.expected) || null : (chosenVehicle?.expected_kmpl as number | null) ?? fuelInfo?.expected_kmpl ?? null
  const filledIn = (v: unknown) => v !== '' && v !== null && v !== undefined
  const back = filledIn(values.closing_km) || filledIn(values.time_in)
  // Used against expected, as soon as the closing readings are typed.
  // Km run, and fuel used against expected. Without the fuel readings: only the expected fuel for those km.
  const kmRead = [values.opening_km, values.closing_km].every(filledIn) && Number(values.closing_km) >= Number(values.opening_km)
  const fuelRead = askFuel && [values.opening_fuel, values.closing_fuel].every(filledIn)
  const comparison = kmRead && (fuelRead || expectedKmpl) ? (() => {
    const run = Math.round((Number(values.closing_km) - Number(values.opening_km)) * 10) / 10
    const used = fuelRead ? Math.round((Number(values.opening_fuel) + refuels - Number(values.closing_fuel)) * 100) / 100 : null
    const expected = expectedKmpl ? Math.round((run / expectedKmpl) * 100) / 100 : null
    const diff = used === null || expected === null ? null : Math.round((used - expected) * 100) / 100
    const pct = diff !== null && expected ? Math.round((100 * diff) / expected) : null
    return { run, used, expected, diff, pct, over: diff !== null && (used as number) > (expected as number) * 1.15 }
  })() : null
  // The same lines, for the box under the form and the message before saving.
  const comparisonLines = comparison ? fuelLines({
    openingKm: Number(values.opening_km), closingKm: Number(values.closing_km),
    openingFuel: fuelRead ? Number(values.opening_fuel) : null, refuels, closingFuel: fuelRead ? Number(values.closing_fuel) : null,
    expectedKmpl,
  }) : []
  const comparisonText = comparisonLines.join('\n')
  const usualDriver = (vehicleId: unknown) => allVehicles.find((v) => String(v.id) === String(vehicleId))?.driver_id ?? ''

  const unitOf = (name: unknown) => categories.find((c) => c.name === name)?.unit ?? ''

  const close = () => {
    const dirty = JSON.stringify(values) !== JSON.stringify(initial)
    if (!dirty || window.confirm('Discard what you typed?')) onClose()
  }

  const set = (name: string, value: unknown) =>
    setValues((old) => {
      const next = { ...old, [name]: value }
      // The pickup time follows the start time, unless someone typed a different one.
      if (name === 'start_time' && 'pickup_time' in next && (!old.pickup_time || old.pickup_time === hourBefore(old.start_time))) {
        next.pickup_time = hourBefore(String(value))
      }
      // A quantity belongs to fuel and the like; it must not stay behind under another category.
      if (name === 'category' && !unitOf(value)) next.qty = ''
      if (screen.endpoint === 'vehicles' && name === 'wheels') {  // only one kind of driver
        if (value === '2W') next.driver_id = ''
        else next.rider_name = next.rider_phone = ''
      }
      if (name === 'category' && 'full_tank' in next && !FUEL.includes(String(value))) next.full_tank = false
      // Where there is a Type box (Vehicle Register), it and the vehicle list agree.
      if ('vehicle_id' in next) {
        const wheelsOf = (id: unknown) => allVehicles.find((v) => String(v.id) === String(id))?.wheels
        if (name === 'vehicle_id' && 'wheels' in next) next.wheels = wheelsOf(value) ?? old.wheels
        if (name === 'wheels' && value && wheelsOf(old.vehicle_id) !== value) next.vehicle_id = ''
        if ('wheels' in next && next.wheels !== '4W') next.driver_id = ''
      }
      // Expenses keep the vehicle by number: the Type follows a listed vehicle, and a vehicle of the other Type is let go.
      if ('vehicle_no' in next && 'wheels' in next) {
        const listed = (no: unknown) => allVehicles.find((v) => plain(v.vehicle_no) === plain(no))
        if (name === 'vehicle_no' && listed(value)) next.wheels = listed(value)!.wheels
        // the vehicle's department, into an empty Department box (or one this form filled in itself)
        if (name === 'vehicle_no' && 'department' in next && listed(value)?.department
          && (!old.department || old.department === auto.current.department)) {
          next.department = listed(value)!.department
          auto.current.department = String(next.department)
        }
        if (name === 'wheels' && value && listed(old.vehicle_no) && listed(old.vehicle_no)!.wheels !== value) next.vehicle_no = ''
      }
      if (name === 'vehicle_id' && 'rented_from' in next && !old.rented_from) {
        next.rented_from = allVehicles.find((v) => String(v.id) === String(value))?.from_whom ?? ''
      }
      // The driver follows the car, unless someone deliberately chose a different one.
      // Not in Vehicle Register (it has a Type): there a driver is given only on purpose.
      if (name === 'vehicle_id' && 'driver_id' in next && !('wheels' in next)) {
        const before = usualDriver(old.vehicle_id)
        if (!old.driver_id || String(old.driver_id) === String(before)) next.driver_id = usualDriver(value)
      }
      // A name typed before brings its phone, and a phone typed before brings its name.
      // Only an empty box, or one this form filled in itself, is filled: what someone typed stays.
      for (const [nameField, phoneField] of screen.contacts ?? []) {
        if (name === nameField) {
          const found = phoneOf(contacts, value)
          if (!old[phoneField] || old[phoneField] === auto.current[phoneField]) {
            next[phoneField] = found
            auto.current[phoneField] = found
          }
        }
        if (name === phoneField) {
          const found = nameOf(contacts, value)
          if (found && (!old[nameField] || old[nameField] === auto.current[nameField])) {
            next[nameField] = found
            auto.current[nameField] = found
          }
        }
      }
      return next
    })

  async function save(event: FormEvent) {
    event.preventDefault()
    if (mustSayTrip && values.trip_id === 'none' && !window.confirm(
      `This fuel bill of ${listedNo?.vehicle_no} is not linked to a trip.\n`
      + 'Its fuel will count at the start of the day, before that day\'s trips.\n\nSave it anyway?')) return
    if (screen.endpoint === 'vehicle-register' && comparison && filledIn(values.time_in) && !row?.time_in
      && !window.confirm(`This trip:\n${comparisonText}${comparison.over ? '\n\nMore than 15% over the expected fuel.' : ''}`
        + '\n\nSave and mark the vehicle returned?')) return
    setSaving(true)
    setError('')
    // Start from the saved row, so a value that is not on this form is not erased.
    const body: Row = { ...row, ...screen.fixed }
    for (const f of screen.fields) {
      let v = values[f.name]
      // a number typed with other spacing is the registered one: "MH 12 AB 1234" -> MH12AB1234
      if (f.type === 'vehicleno' && v) v = allVehicles.find((x) => plain(x.vehicle_no) === plain(v))?.vehicle_no ?? v
      if (f.type === 'trip') body[f.name] = v && v !== 'none' && listedNo ? Number(v) : null
      else if (f.type === 'bool') body[f.name] = Boolean(v)
      else if (v === '' || v === null) {
        // Empty optional values are sent as null; empty text stays text.
        body[f.name] = ['date', 'time', 'number', 'vehicle', 'driver'].includes(f.type ?? '') ? null : ''
        if (f.type === 'number' && f.default !== undefined) body[f.name] = f.default
      } else body[f.name] = ['number', 'vehicle', 'driver'].includes(f.type ?? '') ? Number(v) : v
    }
    try {
      if (!askFuel && screen.endpoint === 'vehicle-register') { body.opening_fuel = null; body.closing_fuel = null }
      const saved = setupNeeded
        ? await api<Row>('fuel/register-with-setup', 'POST', { trip: body, trip_id: row?.id ?? null, rev: row?.rev ?? null,
          setup: setup.skip ? { no_fuel_tracking: true } : { tank_litres: Number(setup.tank), expected_kmpl: Number(setup.expected) } })
        : await api<Row>(row ? `${screen.endpoint}/${row.id}?rev=${row.rev}` : screen.endpoint, row ? 'PUT' : 'POST', body)
      onSaved(saved)
    } catch (e) {
      const message = (e as Error).message
      if (message.startsWith('Not saved:')) window.alert(message)
      setError(message)
      setSaving(false)
    }
  }

  function input(f: Field) {
    const value = values[f.name]
    if (f.type === 'bool') {
      return <input type="checkbox" checked={Boolean(value)} onChange={(e) => set(f.name, e.target.checked)} />
    }
    if (f.type === 'category') {
      return (
        <select value={value ?? ''} onChange={(e) => set(f.name, e.target.value)}>
          {categories.filter((c) => c.active || c.name === value).map((c) => <option key={c.id}>{c.name}</option>)}
        </select>
      )
    }
    if (f.type === 'trip') {
      const known = trips.some((t) => String(t.id) === String(value))
      return (
        <select value={value ?? ''} required={mustSayTrip} onChange={(e) => set(f.name, e.target.value)}>
          <option value="">{mustSayTrip ? 'Pick a trip, or "Not during a trip"' : '—'}</option>
          {trips.map((t) => <option key={t.id} value={String(t.id)}>{t.label}</option>)}
          {value && value !== 'none' && !known && <option value={String(value)}>Trip no. {String(value)}</option>}
          <option value="none">Not during a trip (filled before or between trips)</option>
        </select>
      )
    }
    if (f.type === 'department') {
      // Active departments, and the one this record already has even if it was switched off since.
      const names = departments.filter((d) => d.active || d.name === value).map((d) => d.name as string)
      if (value && !names.includes(value)) names.push(value)
      return (
        <select value={value ?? ''} required={f.required} onChange={(e) => set(f.name, e.target.value)}>
          <option value="">{f.required ? 'Pick a department' : '—'}</option>
          {names.sort((a, b) => a.localeCompare(b)).map((n) => <option key={n}>{n}</option>)}
        </select>
      )
    }
    if (f.type === 'vehicle' || f.type === 'vehicleno') {
      // Only the chosen Type is listed, and typing searches within it.
      const byNo = f.type === 'vehicleno'
      const options = allVehicles.filter((v) => !values.wheels || v.wheels === values.wheels)
        .map((v) => ({ key: byNo ? v.vehicle_no : v.id, label: `${v.vehicle_no} ${v.model}`.trim(), search: `${v.vehicle_no} ${v.model}` }))
      return (
        <VehiclePicker label={f.label} required={f.required} options={options}
          // an old number typed as "MH 12 AB 1234" is the registered MH12AB1234
          value={byNo ? (allVehicles.find((v) => plain(v.vehicle_no) === plain(value))?.vehicle_no ?? value ?? '') : (value ?? '')}
          kept={byNo && value && !allVehicles.some((v) => plain(v.vehicle_no) === plain(value)) ? String(value) : undefined}
          free={byNo}
          onChange={(key) => set(f.name, key)} onRegister={(typed) => setRegistering({ field: f, typed })} />
      )
    }
    if (f.type === 'select' || f.type === 'driver') {
      const options: [string | number, string][] =
        f.type === 'driver' ? [['', '— none —'], ...drivers.map((d) => [d.id, d.name] as [number, string])]
        : f.options!.map((o) => [o, o || '—'])
      return (
        <select value={value ?? ''} required={f.required} onChange={(e) => set(f.name, e.target.value)}>
          {options.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      )
    }
    if (f.type === 'time') {
      return <TimeBox value={value ?? ''} required={f.required} onChange={(v) => set(f.name, v)} />
    }
    if (f.type === 'date') {
      return <DateBox value={value ?? ''} required={f.required} onChange={(v) => set(f.name, v)} />
    }
    const pair = screen.contacts?.find(([n, p]) => n === f.name || p === f.name)
    const isName = pair?.[0] === f.name
    const listed = f.suggest || !!pair
    const used = !listed ? [] : [...new Set([
      ...(isName || !pair ? rows.map((r) => r[f.name]) : []),
      ...(f.name === 'vehicle_no' ? vehicles.map((v) => v.vehicle_no) : []),
      ...(isName ? namesIn(contacts) : []),
      ...(pair && !isName ? phonesOf(contacts, values[pair[0]]) : []),
    ])].filter(Boolean).sort()
    return (
      <>
        <input
          type={f.type ?? 'text'}
          step={f.type === 'number' ? 'any' : undefined}
          min={f.type === 'number' ? 0 : undefined}
          max={['opening_fuel', 'closing_fuel'].includes(f.name) && tank ? tank : undefined}
          required={f.required || (f.name === 'qty' && FUEL.includes(String(values.category))) || f.name === 'opening_fuel'
            || (f.name === 'closing_fuel' && back)}
          value={value ?? ''}
          list={listed ? `list-${f.name}` : undefined}
          onChange={(e) => set(f.name, e.target.value)}
        />
        {listed && <datalist id={`list-${f.name}`}>{used.map((u) => <option key={u} value={u} />)}</datalist>}
      </>
    )
  }

  const driver = drivers.find((d) => String(d.id) === String(values.driver_id))
  const usual = drivers.find((d) => String(d.id) === String(usualDriver(values.vehicle_id)))

  return (
    <>
    <Modal title={`${row ? 'Edit' : 'Add'} ${screen.singular}`} onClose={close}>
      <form onSubmit={save}>
        {note && <p className="notice">{note}</p>}
        <div className="form-grid">
          {screen.fields.filter((f) => f.form !== false && (screen.endpoint !== 'expenses' || f.name !== 'qty' || unitOf(values.category))
            && (f.name !== 'full_tank' || FUEL.includes(String(values.category)))
            && (!['opening_fuel', 'closing_fuel'].includes(f.name) || askFuel)
            && (f.type !== 'trip' || Boolean(listedNo))
            && (screen.endpoint !== 'vehicle-register' || f.name !== 'driver_id' || values.wheels === '4W')
            // Vehicle Master: a 4W has a driver from the Drivers Master, a 2W a typed Name
            && (screen.endpoint !== 'vehicles' || (f.name === 'driver_id' ? values.wheels !== '2W' : !['rider_name', 'rider_phone'].includes(f.name) || values.wheels === '2W'))).map((f) => (
            <label key={f.name} className={f.type === 'bool' ? 'check' : ''}>
              <span>{f.label}{screen.endpoint === 'expenses' && f.name === 'qty' && ` (${unitOf(values.category)})`}
                {(f.required || f.name === 'opening_fuel' || (f.name === 'closing_fuel' && back)
                  || (f.name === 'qty' && FUEL.includes(String(values.category)))) && ' *'}</span>
              {input(f)}
              {f.hint && <small className="muted">{f.hint}</small>}
              {f.name === 'opening_km' && lastKm && <small className="bad">{lastKm}</small>}
              {f.name === 'opening_fuel' && (
                <small className="muted">{lastFuel} {tank ? `On a ${tank} L tank, ½ ≈ ${tank / 2} L.` : ''}</small>
              )}
              {f.name === 'closing_fuel' && refuels > 0 && <small className="muted">Refuelled on this trip: {refuels} L.</small>}
              {f.name === 'bill_date' && values.bill_date && values.date && values.bill_date > values.date && (
                <small className="bad">The bill date is later than the expense date. Check both.</small>
              )}
              {f.type === 'driver' && driver?.phone && <small>Phone: {driver.phone}</small>}
              {f.type === 'driver' && screen.endpoint === 'trips' && usual && driver && usual.id !== driver.id && (
                <small className="bad">This car's usual driver is {usual.name}.</small>
              )}
            </label>
          ))}
        </div>
        {setupNeeded && (
          <fieldset className="fuel-setup">
            <legend>Set up fuel tracking for {String(chosenVehicle?.vehicle_no)} (asked only once)</legend>
            <label className="check"><span>Don't track fuel for this vehicle (hired or personal)</span>
              <input type="checkbox" checked={setup.skip} onChange={(e) => setSetup({ ...setup, skip: e.target.checked })} /></label>
            {!setup.skip && (
              <div className="form-grid">
                <label><span>Tank size (L) *</span>
                  <input type="number" step="any" min="0" required value={setup.tank} onChange={(e) => setSetup({ ...setup, tank: e.target.value })} /></label>
                <label><span>Expected average (km/L) *</span>
                  <input type="number" step="any" min="0" required value={setup.expected} onChange={(e) => setSetup({ ...setup, expected: e.target.value })} />
                  <small className="muted">What this vehicle should normally give, e.g. 45 for a bike, 12 for a car.</small></label>
                <p className="muted">The opening fuel of this trip is its starting fuel, from {showDate(values.date)}. Saved to the Vehicle Master with this trip.</p>
              </div>
            )}
          </fieldset>
        )}
        {comparison && (
          <div className={`fuel-compare ${comparison.over ? 'bad' : ''}`}>
            <b>This trip</b>
            {comparisonLines.map((line) => <div key={line}>{line}</div>)}
            {comparison.over && <div><b>More than 15% over the expected fuel.</b></div>}
            <small className="muted">{FUEL_RULE}</small>
          </div>
        )}
        {error && <p className="error">{error}</p>}
        <div className="actions">
          <button type="button" onClick={close}>Cancel</button>
          <button type="submit" className="primary" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
        </div>
      </form>
    </Modal>
    {registering && (
      // Beside the form, not inside it: a form cannot hold another form.
      <RecordForm screen={SCREENS.vehicles} row={null} rows={[]} vehicles={allVehicles} drivers={drivers}
        note="This vehicle will be added to the Vehicle Master and chosen here."
        preset={{ vehicle_no: registering.typed.toUpperCase(), ...(values.wheels ? { wheels: values.wheels } : {}) }}
        onClose={() => setRegistering(null)}
        onSaved={(saved) => {
          setAdded((old) => [...old, saved])
          // Set directly: the list behind `set` does not know the new vehicle yet.
          setValues((old) => ({
            ...old, [registering.field.name]: registering.field.type === 'vehicleno' ? saved.vehicle_no : saved.id,
            ...('wheels' in old ? { wheels: saved.wheels } : {}),
          }))
          setRegistering(null)
        }} />
    )}
    </>
  )
}
