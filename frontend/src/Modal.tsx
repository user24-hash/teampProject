import { ReactNode, useEffect, useRef } from 'react'

/** The browser's own <dialog>: it keeps the keyboard inside and blocks the page behind. */
export default function Modal({ title, onClose, children, wide }:
  { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current!
    const opener = document.activeElement as HTMLElement | null
    dialog.showModal()
    // Start typing straight away: focus the first box rather than the close button.
    dialog.querySelector<HTMLElement>('input, select, textarea')?.focus()
    return () => {
      dialog.close()
      opener?.focus()
    }
  }, [])

  return (
    <dialog ref={ref} className={wide ? 'modal wide' : 'modal'} aria-label={title}
      // Escape arrives here when focus was lost, for example after the pressed button was disabled.
      onCancel={(e) => { e.preventDefault(); onClose() }}
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          e.preventDefault()
          onClose()
        }
      }}>
      <header>
        <h2>{title}</h2>
        <button type="button" onClick={onClose} aria-label="Close">✕</button>
      </header>
      {children}
    </dialog>
  )
}
