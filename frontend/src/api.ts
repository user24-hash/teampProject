export type Row = Record<string, any>

const inHand = (): Promise<number> =>
  fetch('/api/money/balance').then((r) => r.json()).then((m) => m.balance).catch(() => NaN)

export async function api<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  // A change to money may take the balance below zero. It is saved, and the person is told.
  const money = method !== 'GET' && /^(expenses|money|pay\/(salary|rent))/.test(path)
  const before = money ? await inHand() : NaN
  let response: Response
  try {
    response = await fetch('/api/' + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('Cannot reach the server. Is the app still running on the main computer?')
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    if (Array.isArray(detail)) {
      throw new Error(detail.map((d) => `${String(d.loc.at(-1)).replace(/_/g, ' ')}: ${d.msg.replace('Value error, ', '')}`).join('\n'))
    }
    throw new Error(detail || `Request failed (${response.status})`)
  }
  const result = (response.status === 204 ? undefined : await response.json()) as T
  if (before >= 0) {
    const after = await inHand()
    if (after < 0) window.alert(`Saved, but the balance in hand is now below zero (${rupees(after)}).`)
  }
  return result
}

export const rupees = (n: number) => '₹' + n.toLocaleString('en-IN', { maximumFractionDigits: 2 })

/** 2026-12-10 -> 10-12-2026 */
export const showDate = (iso?: string | null) => (iso ? iso.slice(0, 10).split('-').reverse().join('-') : '')

/** 18:41 or 18:41:00 -> 06:41 PM, the same on every computer */
export const showTime = (time?: string | null) => {
  if (!time) return ''
  const hour = Number(time.slice(0, 2))
  return `${String(hour % 12 || 12).padStart(2, '0')}:${time.slice(3, 5)} ${hour < 12 ? 'AM' : 'PM'}`
}

/** The browser clipboard API does not work over plain http://<pc-ip>, so there is a fallback. */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    /* fall through to the old way */
  }
  const box = document.createElement('textarea')
  box.value = text
  box.style.position = 'fixed'
  box.style.opacity = '0'
  document.body.appendChild(box)
  box.select()
  const ok = document.execCommand('copy')
  box.remove()
  return ok
}

/** Today on this computer's clock, as 2026-12-07. */
export const todayIso = () => {
  const d = new Date()
  return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, '0')).join('-')
}
