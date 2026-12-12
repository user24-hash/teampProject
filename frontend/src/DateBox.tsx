import { useEffect, useRef, useState } from 'react'
import { showDate } from './api'

/** "10-12-2026", "10/12/2026", "10122026" or "2026-12-10" -> "2026-12-10"; null if it is not a real date. */
function toIso(text: string): string | null {
  const t = text.trim()
  const typed = t.match(/^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4})$/) ?? t.match(/^(\d{2})(\d{2})(\d{4})$/)
  const iso = typed ? `${typed[3]}-${typed[2].padStart(2, '0')}-${typed[1].padStart(2, '0')}` : t
  const real = /^\d{4}-\d{2}-\d{2}$/.test(iso) && !Number.isNaN(Date.parse(iso)) && new Date(iso).toISOString().startsWith(iso)
  return real ? iso : null
}

/** A date typed as DD-MM-YYYY on every computer, with a calendar to pick from. */
export default function DateBox({ value, onChange, required }:
  { value: string; onChange: (v: string) => void; required?: boolean }) {
  const [text, setText] = useState(() => showDate(value))
  const box = useRef<HTMLInputElement>(null)
  useEffect(() => setText(showDate(value)), [value])
  const wrong = text !== '' && toIso(text) === null
  useEffect(() => box.current!.setCustomValidity(wrong ? 'Type the date as DD-MM-YYYY' : ''), [wrong])

  return (
    <span className="datebox">
      <input ref={box} type="text" inputMode="numeric" placeholder="DD-MM-YYYY" value={text} required={required}
        onChange={(e) => {
          setText(e.target.value)
          const iso = e.target.value ? toIso(e.target.value) : ''
          if (iso !== null) onChange(iso)
        }}
        onBlur={() => { const iso = toIso(text); if (iso) setText(showDate(iso)) }} />
      <span className="calendar" title="Open calendar">
        <span aria-hidden="true">📅</span>
        <input type="date" aria-label="Open calendar" tabIndex={-1} value={value}
          onClick={(e) => e.currentTarget.showPicker?.()}
          onChange={(e) => { setText(showDate(e.target.value)); onChange(e.target.value) }} />
      </span>
    </span>
  )
}
