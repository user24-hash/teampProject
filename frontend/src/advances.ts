/** Money given as advance, and how much of each is used by the expenses marked against it. */
import { Row } from './api'

export interface Advance extends Row { used: number; left: number; count: number }

const round = (n: number) => Math.round(n * 100) / 100
export const sum = (rows: Row[]) => round(rows.reduce((s, r) => s + r.amount, 0))

export const advanceUse = (entries: Row[], expenses: Row[]): Advance[] =>
  entries.filter((e) => e.kind === 'Advance')
    .sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id)
    .map((e) => {
      const lines = expenses.filter((x) => x.advance_id === e.id)
      return { ...e, count: lines.length, used: sum(lines), left: round(e.amount - sum(lines)) } as Advance
    })

