import { useCallback, useEffect, useState } from 'react'
import { api, rupees } from '../api'
import DataTable from '../DataTable'
import { SCREENS } from '../screens'

export function Card({ label, value, note, tone }: { label: string; value: string | number; note?: string; tone?: string }) {
  return (
    <div className={`card ${tone ?? ''}`}>
      <span>{label}</span>
      <b>{value}</b>
      {note && <small>{note}</small>}
    </div>
  )
}

export default function Money() {
  const [m, setM] = useState<any>(null)
  const load = useCallback(() => { api('money/balance').then(setM).catch(() => setM(null)) }, [])
  useEffect(load, [load])
  return (
    <>
      <h1>Money</h1>
      {m && (
        <div className="cards">
          <Card label="Balance in hand" value={rupees(m.balance)} note="Advances − POs" tone={m.balance < 0 ? 'bad' : 'ok'} />
          <Card label="Advance received" value={rupees(m.advance)} />
          <Card label="Billed (PO)" value={rupees(m.billed)} />
          <Card label="Not billed yet" value={rupees(m.unbilled)} />
          <Card label="Total spent" value={rupees(m.spent)} />
        </div>
      )}
      <p className="notice">
        For expenses already entered here, use <b>Create PO request</b> on the Expenses screen. Adding a PO here as well would count that money twice.
      </p>
      <DataTable screen={SCREENS.money} onChanged={load} sub />
    </>
  )
}
