import { useEffect, useRef, useState } from 'react'
import DateBox from './DateBox'

export interface Choice { value: string; label: string }

interface Props {
  label: string
  /** how the column reads: sets the words on the sort buttons */
  kind?: 'text' | 'number' | 'date'
  /** a list to pick one value from */
  choices?: Choice[]
  value?: string
  onPick?: (value: string) => void
  /** a From / To range, for the date a list is kept by */
  range?: { from: string; to: string; onFrom: (v: string) => void; onTo: (v: string) => void }
  sort?: { dir: '' | 'up' | 'down'; onSort: (down: boolean) => void }
}

const WORDS = {
  text: ['A → Z', 'Z → A'],
  number: ['Smallest first', 'Largest first'],
  date: ['Oldest first', 'Newest first'],
}

/** The ▾ in a column heading: sort, find a value, and filter, all in one small panel. */
export default function ColumnMenu({ label, kind = 'text', choices, value = '', onPick, range, sort }: Props) {
  const [open, setOpen] = useState(false)
  const [find, setFind] = useState('')
  const [at, setAt] = useState({ top: 0, left: 0 })
  const button = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const active = Boolean(value || range?.from || range?.to)

  function toggle() {
    if (open) return setOpen(false)
    const r = button.current!.getBoundingClientRect()
    setAt({ top: r.bottom + 4, left: Math.max(8, Math.min(r.left, window.innerWidth - 280)) })
    setFind('')
    setOpen(true)
  }

  useEffect(() => {
    if (!open) return
    // The panel is fixed to the screen, so it is not cut off by the table; it closes when anything else is used.
    const outside = (e: MouseEvent) => {
      if (!panel.current?.contains(e.target as Node) && !button.current?.contains(e.target as Node)) setOpen(false)
    }
    const close = (e: Event) => { if (!panel.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', outside)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    panel.current?.querySelector<HTMLElement>('input[type=search], button')?.focus()
    return () => {
      document.removeEventListener('mousedown', outside)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [open])

  const shown = (choices ?? []).filter((c) => c.label.toLowerCase().includes(find.trim().toLowerCase()))
  const pick = (v: string) => { onPick?.(v); setOpen(false); button.current?.focus() }
  const [up, down] = WORDS[kind]

  return (
    <>
      <button ref={button} type="button" className={`colmenu${active ? ' on' : ''}`} aria-haspopup="dialog" aria-expanded={open}
        aria-label={`${label}: sort and filter${active ? ' (filter on)' : ''}`} title="Sort and filter" onClick={toggle}>
        ▾
      </button>
      {open && (
        <div ref={panel} className="colpanel" role="dialog" aria-label={`${label}: sort and filter`} style={at}
          onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setOpen(false); button.current?.focus() } }}>
          {sort && (
            <div className="colsort">
              <button type="button" aria-pressed={sort.dir === 'up'} onClick={() => { sort.onSort(false); setOpen(false) }}>↑ {up}</button>
              <button type="button" aria-pressed={sort.dir === 'down'} onClick={() => { sort.onSort(true); setOpen(false) }}>↓ {down}</button>
            </div>
          )}
          {range && (
            <div className="colrange">
              <label>From <DateBox value={range.from} onChange={range.onFrom} /></label>
              <label>To <DateBox value={range.to} onChange={range.onTo} /></label>
            </div>
          )}
          {choices && onPick && (
            <>
              {choices.length > 7 && (
                <input type="search" placeholder={`Find in ${label}…`} aria-label={`Find in ${label}`} value={find}
                  onChange={(e) => setFind(e.target.value)} />
              )}
              <ul role="listbox" aria-label={label}>
                <li><button type="button" role="option" aria-selected={!value} onClick={() => pick('')}>All</button></li>
                {shown.map((c) => (
                  <li key={c.value}>
                    <button type="button" role="option" aria-selected={value === c.value} onClick={() => pick(c.value)}>{c.label || '—'}</button>
                  </li>
                ))}
                {!shown.length && <li className="muted">Nothing matches “{find}”.</li>}
              </ul>
            </>
          )}
          {active && (
            <button type="button" className="colclear"
              onClick={() => { onPick?.(''); range?.onFrom(''); range?.onTo(''); setOpen(false) }}>
              Clear this filter
            </button>
          )}
        </div>
      )}
    </>
  )
}
