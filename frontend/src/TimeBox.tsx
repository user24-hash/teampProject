import { useEffect, useRef, useState } from 'react'

/** "6", "6:30", "0630", "18:30" -> hour and minute as typed; null if it is not a time. */
function parse(text: string): { h: number; m: number } | null {
  const t = text.trim().match(/^(\d{1,2})(?:[:.]?(\d{2}))?$/)
  if (!t) return null
  const h = Number(t[1]), m = Number(t[2] ?? 0)
  return h <= 23 && m <= 59 ? { h, m } : null
}

const two = (n: number) => String(n).padStart(2, '0')

/** "18:41" -> the box "06:41" and "PM" */
function split(value: string): { text: string; pm: boolean } {
  if (!value) return { text: '', pm: false }
  const h = Number(value.slice(0, 2))
  return { text: `${two(h % 12 || 12)}:${value.slice(3, 5)}`, pm: h >= 12 }
}

/**
 * A time typed as hh:mm with an AM / PM choice, the same on every computer
 * (the browser's own time box follows that computer's Windows settings). Typing 18:30 means 06:30 PM.
 */
export default function TimeBox({ value, onChange, required }:
  { value: string; onChange: (v: string) => void; required?: boolean }) {
  const start = split(value)
  const [text, setText] = useState(start.text)
  const [pm, setPm] = useState(start.pm)
  const box = useRef<HTMLInputElement>(null)
  // a value changed from outside (the pickup time follows the start time); not the one just typed here
  const mine = useRef(value)
  useEffect(() => {
    if (value === mine.current) return
    mine.current = value
    const now = split(value)
    setText(now.text)
    setPm(now.pm)
  }, [value])
  const wrong = text !== '' && parse(text) === null
  useEffect(() => box.current!.setCustomValidity(wrong ? 'Type the time as hh:mm, e.g. 06:30' : ''), [wrong])

  /** What is in the boxes as HH:MM (24-hour), '' if empty, null if wrong. */
  function compose(nextText: string, nextPm: boolean): string | null {
    if (nextText.trim() === '') return ''
    const t = parse(nextText)
    if (!t) return null
    // 13 to 23, and 0, are plainly 24-hour; 1 to 12 take the AM / PM choice
    const hour = t.h >= 13 || t.h === 0 ? t.h : (t.h % 12) + (nextPm ? 12 : 0)
    return `${two(hour)}:${two(t.m)}`
  }

  function change(nextText: string, nextPm: boolean) {
    setText(nextText)
    setPm(nextPm)
    const v = compose(nextText, nextPm)
    if (v !== null) {
      mine.current = v
      onChange(v)
    }
  }

  return (
    <span className="timebox">
      <input ref={box} type="text" inputMode="numeric" placeholder="hh:mm" value={text} required={required}
        onChange={(e) => change(e.target.value, pm)}
        onBlur={() => { const v = compose(text, pm); if (v) { const s = split(v); setText(s.text); setPm(s.pm) } }} />
      <select aria-label="AM or PM" value={pm ? 'PM' : 'AM'} onChange={(e) => change(text, e.target.value === 'PM')}>
        <option>AM</option>
        <option>PM</option>
      </select>
    </span>
  )
}
