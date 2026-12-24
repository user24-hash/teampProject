/**
 * Drag-to-scroll for every wide table: hold the mouse button anywhere in a table's scroll box and drag left or right.
 * Installed once for the whole page, so current and future tables get it without code of their own.
 * The native scrollbar, Shift + wheel and touch swipes still work; clicks on controls are never taken over.
 */

const CONTROLS = 'button, a, input, select, textarea, label, summary, [contenteditable], [role="button"], [role="option"], dialog.colpanel, .colpanel'
const THRESHOLD = 6 // px of sideways movement before a press becomes a drag (so a click stays a click)

/** The nearest box that scrolls sideways and holds a table (or the attendance grid); null when nothing can scroll. */
export function scrollBoxOf(start: Element | null): HTMLElement | null {
  for (let el = start; el && el !== document.body; el = el.parentElement) {
    if (!(el instanceof HTMLElement)) continue
    const overflow = getComputedStyle(el).overflowX
    if ((overflow === 'auto' || overflow === 'scroll') && el.scrollWidth > el.clientWidth + 1
      && (el.querySelector('table') || el.classList.contains('month-grid'))) return el
  }
  return null
}

export function installDragScroll() {
  let box: HTMLElement | null = null
  let startX = 0
  let startY = 0
  let startLeft = 0
  let dragging = false
  let swallowClick = false

  // The grab cursor shows only where a drag would scroll something.
  document.addEventListener('pointerover', (e) => {
    const target = e.target as Element
    const found = e.pointerType === 'mouse' ? scrollBoxOf(target) : null
    document.querySelectorAll('.drag-scroll').forEach((el) => { if (el !== found) el.classList.remove('drag-scroll') })
    found?.classList.add('drag-scroll')
  })

  document.addEventListener('pointerdown', (e) => {
    // Mouse only (touch scrolls natively); left button; not on a control, and not on the scrollbar itself.
    if (e.pointerType !== 'mouse' || e.button !== 0 || (e.target as Element).closest(CONTROLS)) return
    const found = scrollBoxOf(e.target as Element)
    if (!found) return
    const rect = found.getBoundingClientRect()
    if (e.clientY > rect.top + found.clientHeight) return // the press is on the horizontal scrollbar
    box = found
    startX = e.clientX
    startY = e.clientY
    startLeft = found.scrollLeft
    dragging = false
  })

  document.addEventListener('pointermove', (e) => {
    if (!box) return
    const dx = e.clientX - startX
    if (!dragging) {
      // Only a mostly sideways movement starts a drag; a downward one is left alone (text selection, page scroll).
      if (Math.abs(dx) < THRESHOLD || Math.abs(dx) < Math.abs(e.clientY - startY)) return
      dragging = true
      box.classList.add('drag-scrolling')
      window.getSelection()?.removeAllRanges()
    }
    box.scrollLeft = startLeft - dx
    e.preventDefault()
  })

  const stop = () => {
    if (box && dragging) {
      box.classList.remove('drag-scrolling')
      swallowClick = true // the click that ends a drag must not tick a row or open anything
      setTimeout(() => { swallowClick = false }, 0)
    }
    box = null
    dragging = false
  }
  document.addEventListener('pointerup', stop)
  document.addEventListener('pointercancel', stop)
  window.addEventListener('blur', stop)
  document.addEventListener('click', (e) => {
    if (swallowClick) {
      e.stopPropagation()
      e.preventDefault()
      swallowClick = false
    }
  }, true)

  // Shift + wheel scrolls a wide table sideways (only that table, never the page).
  document.addEventListener('wheel', (e) => {
    if (!e.shiftKey || e.deltaX !== 0) return // a trackpad's own sideways swipe is left to the browser
    const found = scrollBoxOf(e.target as Element)
    if (!found) return
    found.scrollLeft += e.deltaY
    e.preventDefault()
  }, { passive: false })
}
