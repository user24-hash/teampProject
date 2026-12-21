import { FormEvent, useEffect, useRef, useState } from 'react'
import { api, Row } from './api'
import { Contact, nameOf, namesIn, phoneOf, phonesOf } from './contacts'
import DateBox from './DateBox'
import { hourBefore } from './demos'
import Modal from './Modal'
import TimeBox from './TimeBox'
import { Field, SCREENS, Screen } from './screens'
import VehiclePicker from './VehiclePicker'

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
  useEffect(() => {
    if (screen.contacts) api<Contact[]>('contacts').then(setContacts).catch(() => { /* the form works without it */ })
    if (screen.fields.some((f) => f.name === 'department')) api<Row[]>('departments').then(setDepartments).catch(() => { /* the saved value still shows */ })
  }, [screen])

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
    setSaving(true)
    setError('')
    // Start from the saved row, so a value that is not on this form is not erased.
    const body: Row = { ...row, ...screen.fixed }
    for (const f of screen.fields) {
      let v = values[f.name]
      // a number typed with other spacing is the registered one: "MH 12 AB 1234" -> MH12AB1234
      if (f.type === 'vehicleno' && v) v = allVehicles.find((x) => plain(x.vehicle_no) === plain(v))?.vehicle_no ?? v
      if (f.type === 'bool') body[f.name] = Boolean(v)
      else if (v === '' || v === null) {
        // Empty optional values are sent as null; empty text stays text.
        body[f.name] = ['date', 'time', 'number', 'vehicle', 'driver'].includes(f.type ?? '') ? null : ''
        if (f.type === 'number' && f.default !== undefined) body[f.name] = f.default
      } else body[f.name] = ['number', 'vehicle', 'driver'].includes(f.type ?? '') ? Number(v) : v
    }
    try {
      const saved = await api<Row>(row ? `${screen.endpoint}/${row.id}?rev=${row.rev}` : screen.endpoint, row ? 'PUT' : 'POST', body)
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
          required={f.required}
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
          {screen.fields.filter((f) => (screen.endpoint !== 'expenses' || f.name !== 'qty' || unitOf(values.category))
            && (screen.endpoint !== 'vehicle-register' || f.name !== 'driver_id' || values.wheels === '4W')).map((f) => (
            <label key={f.name} className={f.type === 'bool' ? 'check' : ''}>
              <span>{f.label}{screen.endpoint === 'expenses' && f.name === 'qty' && ` (${unitOf(values.category)})`}{f.required && ' *'}</span>
              {input(f)}
              {f.hint && <small className="muted">{f.hint}</small>}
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
