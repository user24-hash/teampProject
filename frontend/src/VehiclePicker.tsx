import { KeyboardEvent, useState } from 'react'

export interface VehicleOption {
  key: string | number
  label: string
  /** typed text is matched against this as well as the label */
  search: string
}

const plain = (text: string) => text.toUpperCase().replace(/[^A-Z0-9]/g, '')

/**
 * A vehicle list that can be searched by typing. Normally only a listed vehicle can be chosen, and
 * one that is not listed is added through the "Register" button. With free, whatever is typed is the
 * value (a number that is not in the Vehicle Master), and the list only helps.
 */
export default function VehiclePicker({ value, options, label, required, kept, free, onChange, onRegister }: {
  value: string | number
  options: VehicleOption[]
  label: string
  required?: boolean
  /** a value saved earlier that is no longer in the list (an unregistered number): shown, and may stay */
  kept?: string
  /** any typed number is accepted; the list is a help */
  free?: boolean
  onChange: (key: string | number) => void
  onRegister: (typed: string) => void
}) {
  const [query, setQuery] = useState<string | null>(null)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  // Enter only chooses once the person has typed or used the arrow keys; before that it belongs to the form.
  const [steered, setSteered] = useState(false)
  // free: the box starts from the number itself; the list is filtered only once something is typed
  const [touched, setTouched] = useState(false)
  // free: with nothing in the list matching, Enter saves the form, unless the arrow keys were used to reach "Register"
  const [arrowed, setArrowed] = useState(false)

  const chosen = options.find((o) => String(o.key) === String(value))
  const shownValue = chosen?.label ?? (value !== '' && kept ? `${kept} (not registered)` : '')
  const needle = plain(free && !touched ? '' : query ?? '')
  const found = needle ? options.filter((o) => plain(o.search).includes(needle)) : options
  const rows: (VehicleOption | null)[] = [...(required ? [] : [null]), ...found] // null: "— none —"
  const registerAt = rows.length // the Register button is the last stop for the arrow keys

  const close = () => { setOpen(false); setQuery(null); setSteered(false); setTouched(false); setArrowed(false) }
  const register = () => { const typed = (query ?? '').trim(); close(); onRegister(typed) }
  const show = () => {
    if (open) return
    setOpen(true)
    const at = rows.findIndex((o) => o && String(o.key) === String(value)) // start on the current vehicle
    setActive(at >= 0 ? at : 0)
  }
  const pick = (o: VehicleOption | null) => { onChange(o ? o.key : ''); close() }

  function keys(e: KeyboardEvent) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      show()
      setSteered(true)
      setArrowed(true)
      setActive((i) => Math.min(Math.max(i + (e.key === 'ArrowDown' ? 1 : -1), 0), registerAt))
    } else if (e.key === 'Enter' && open && steered && !(free && !found.length && !arrowed)) {
      // (free and nothing in the list matches: the typed number is the value, and Enter saves the form)
      e.preventDefault() // choose, do not save the form
      if (active === registerAt) register()
      else if (rows[active] !== undefined) pick(rows[active])
    } else if (e.key === 'Escape' && open) {
      e.preventDefault() // the dialog would otherwise close itself on Escape
      e.stopPropagation() // closes the list, not the form
      close()
    }
  }

  return (
    <span className="picker">
      <input type="text" role="combobox" aria-label={label} aria-expanded={open} aria-autocomplete="list"
        autoComplete="off" placeholder="Type to search" required={required}
        value={query ?? (free ? (chosen?.label ?? String(value ?? '')) : shownValue)}
        onFocus={(e) => { show(); if (free) setQuery(String(value ?? '')); e.currentTarget.select() }}
        onClick={show} // the box may already have the focus
        onChange={(e) => {
          setQuery(e.target.value)
          setOpen(true)
          setTouched(true)
          setActive(required ? 0 : 1)
          setSteered(true)
          setArrowed(false)
          if (free) onChange(e.target.value.toUpperCase()) // what is typed is the value
        }}
        onBlur={close} onKeyDown={keys} />
      {open && (
        // mouse down must not take the focus from the box, or the list would close before the click
        <ul role="listbox" onMouseDown={(e) => e.preventDefault()}>
          {rows.map((o, i) => (
            <li key={o ? o.key : 'none'} role="option" aria-selected={i === active} className={i === active ? 'active' : ''}
              onMouseEnter={() => setActive(i)} onClick={() => pick(o)}>{o ? o.label : '— none —'}</li>
          ))}
          {!found.length && <li className="muted">{query
            ? (free ? `“${query.trim().toUpperCase()}” is not in the Vehicle Master. It is saved as typed.` : `No registered vehicle matches “${query}”.`)
            : 'No vehicles to choose from.'}</li>}
          <li className={`register${active === registerAt ? ' active' : ''}`} onMouseEnter={() => setActive(registerAt)}>
            <button type="button" tabIndex={-1} onClick={register}>
              + Register {query?.trim() ? `“${query.trim().toUpperCase()}”` : 'a new vehicle'} in the Vehicle Master{free ? ' (optional)' : ''}
            </button>
          </li>
        </ul>
      )}
    </span>
  )
}
