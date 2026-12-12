import { ReactNode, useCallback, useEffect, useState } from 'react'
import { api, rupees } from '../api'
import DataTable from '../DataTable'
import { SCREENS } from '../screens'

export function Card({ label, value, note, tone, onClick }:
  { label: string; value: string | number; note?: string; tone?: string; onClick?: () => void }) {
  const inside: ReactNode = (
    <>
      <span>{label}</span>
      <b>{value}</b>
      {note && <small>{note}</small>}
    </>
  )
  return onClick
    ? <button type="button" className={`card link ${tone ?? ''}`} onClick={onClick}>{inside}</button>
    : <div className={`card ${tone ?? ''}`}>{inside}</div>
}

const TABS = [['expenses', 'Expenses'], ['advances', 'Advances'], ['pos', 'POs']] as const
type Tab = (typeof TABS)[number][0]

/** The tab is part of the address: #/money, #/money/advances, #/money/pos. (#/expenses opens the first tab.) */
function tabOfAddress(): Tab {
  const [page, sub] = window.location.hash.replace('#/', '').split('/')
  return page === 'money' && TABS.some(([key]) => key === sub) ? (sub as Tab) : 'expenses'
}

/** Expenses, advances and POs on one screen, with the money figures always in view. */
export default function Money() {
  const tab = tabOfAddress()
  const [m, setM] = useState<any>(null)
  // A card can open the expenses already filtered; the number makes the list start afresh.
  const [preset, setPreset] = useState<{ id: number; filters: Record<string, string> }>({ id: 0, filters: {} })
  const load = useCallback(() => { api('money/balance').then(setM).catch(() => setM(null)) }, [])
  useEffect(load, [load])

  const go = (to: Tab) => { window.location.hash = to === 'expenses' ? '#/money' : `#/money/${to}` }
  const showExpenses = (filters: Record<string, string>) => { setPreset((p) => ({ id: p.id + 1, filters })); go('expenses') }

  return (
    <>
      <h1>Money & Expenses</h1>
      {m && (
        <div className="cards">
          <Card label="Balance in hand" value={rupees(m.balance)} note="Advances − POs" tone={m.balance < 0 ? 'bad' : 'ok'} />
          <Card label="Advance received" value={rupees(m.advance)} note="Show advances" onClick={() => go('advances')} />
          <Card label="Billed (PO)" value={rupees(m.billed)} note="Show POs" onClick={() => go('pos')} />
          <Card label="Not billed yet" value={rupees(m.unbilled)} note="Show these expenses" onClick={() => showExpenses({ po_id: 'None' })} />
          <Card label="Total spent" value={rupees(m.spent)} note="Show all expenses" onClick={() => showExpenses({})} />
        </div>
      )}
      <div className="tabs switch-view" role="group" aria-label="Choose screen">
        {TABS.map(([key, label]) => (
          <button key={key} aria-pressed={tab === key} className={tab === key ? 'primary' : ''} onClick={() => go(key)}>{label}</button>
        ))}
      </div>
      {tab === 'pos' ? (
        <>
          <p className="notice">
            A PO is made from the <b>Expenses</b> tab with <b>Create PO request</b>. Add one here only for money that has no expense
            lines. Adding a PO here for expenses already entered would count that money twice.
          </p>
          <DataTable key="pos" screen={SCREENS.pos} onChanged={load} sub />
        </>
      ) : (
        // one list for both: the Advances tab shows the advances of the same data
        <DataTable key={`expenses${preset.id}`} screen={SCREENS.expenses} onChanged={load} sub
          view={tab} onView={go} initialFilters={preset.filters} />
      )}
    </>
  )
}
