import { FormEvent, useState } from 'react'
import { api, Row } from './api'
import DateBox from './DateBox'
import { hourBefore } from './demos'
import Modal from './Modal'
import { Field, Screen } from './screens'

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
}

export default function RecordForm({ screen, row, note, rows, vehicles, drivers, onClose, onSaved, categories = [] }: Props) {
  const [initial] = useState<Row>(() =>
    Object.fromEntries(screen.fields.map((f) => {
      const value = row ? row[f.name] : f.default
      if (f.type === 'time' && value) return [f.name, String(value).slice(0, 5)]
      return [f.name, value ?? (f.type === 'bool' ? false : '')]
    })),
  )
  const [values, setValues] = useState<Row>(initial)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const usualDriver = (vehicleId: unknown) => vehicles.find((v) => String(v.id) === String(vehicleId))?.driver_id ?? ''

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
        const wheelsOf = (id: unknown) => vehicles.find((v) => String(v.id) === String(id))?.wheels
        if (name === 'vehicle_id' && 'wheels' in next) next.wheels = wheelsOf(value) ?? old.wheels
        if (name === 'wheels' && value && wheelsOf(old.vehicle_id) !== value) next.vehicle_id = ''
        if ('wheels' in next && next.wheels !== '4W') next.driver_id = ''
      }
      if (name === 'vehicle_id' && 'rented_from' in next && !old.rented_from) {
        next.rented_from = vehicles.find((v) => String(v.id) === String(value))?.from_whom ?? ''
      }
      // The driver follows the car, unless someone deliberately chose a different one.
      // Not in Vehicle Register (it has a Type): there a driver is given only on purpose.
      if (name === 'vehicle_id' && 'driver_id' in next && !('wheels' in next)) {
        const before = usualDriver(old.vehicle_id)
        if (!old.driver_id || String(old.driver_id) === String(before)) next.driver_id = usualDriver(value)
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
      const v = values[f.name]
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
    if (f.type === 'select' || f.type === 'vehicle' || f.type === 'driver') {
      const options: [string | number, string][] =
        f.type === 'vehicle' ? [['', '— none —'], ...vehicles.filter((v) => !values.wheels || v.wheels === values.wheels).map((v) => [v.id, `${v.vehicle_no} ${v.model}`] as [number, string])]
        : f.type === 'driver' ? [['', '— none —'], ...drivers.map((d) => [d.id, d.name] as [number, string])]
        : f.options!.map((o) => [o, o || '—'])
      return (
        <select value={value ?? ''} required={f.required} onChange={(e) => set(f.name, e.target.value)}>
          {options.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      )
    }
    if (f.type === 'date') {
      return <DateBox value={value ?? ''} required={f.required} onChange={(v) => set(f.name, v)} />
    }
    const used = f.suggest
      ? [...new Set([...rows.map((r) => r[f.name]), ...(f.name === 'vehicle_no' ? vehicles.map((v) => v.vehicle_no) : [])])].filter(Boolean).sort()
      : []
    return (
      <>
        <input
          type={f.type ?? 'text'}
          step={f.type === 'number' ? 'any' : undefined}
          min={f.type === 'number' ? 0 : undefined}
          required={f.required}
          value={value ?? ''}
          list={f.suggest ? `list-${f.name}` : undefined}
          onChange={(e) => set(f.name, e.target.value)}
        />
        {f.suggest && <datalist id={`list-${f.name}`}>{used.map((u) => <option key={u} value={u} />)}</datalist>}
      </>
    )
  }

  const driver = drivers.find((d) => String(d.id) === String(values.driver_id))
  const usual = drivers.find((d) => String(d.id) === String(usualDriver(values.vehicle_id)))

  return (
    <Modal title={`${row ? 'Edit' : 'Add'} ${screen.singular}`} onClose={close}>
      <form onSubmit={save}>
        {note && <p className="notice">{note}</p>}
        <div className="form-grid">
          {screen.fields.filter((f) => (screen.endpoint !== 'expenses' || f.name !== 'qty' || unitOf(values.category))
            && (screen.endpoint !== 'vehicle-register' || f.name !== 'driver_id' || values.wheels === '4W')).map((f) => (
            <label key={f.name} className={f.type === 'bool' ? 'check' : ''}>
              <span>{f.label}{screen.endpoint === 'expenses' && f.name === 'qty' && ` (${unitOf(values.category)})`}{f.required && ' *'}</span>
              {input(f)}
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
  )
}
