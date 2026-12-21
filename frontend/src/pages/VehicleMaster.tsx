import { useCallback, useEffect, useState } from 'react'
import { api, Row } from '../api'
import DataTable from '../DataTable'
import PayPanel from '../PayPanel'
import { SCREENS } from '../screens'
import HireMonth from './HireMonth'

const TABS = [['list', 'Vehicle list'], ['fuel', 'Fuel and km'], ['month', 'Month record'], ['rent', 'Hire and rent']] as const

export default function VehicleMaster({ start }: { start: 'list' | 'rent' }) {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>(start)
  const [version, setVersion] = useState(0) // goes up after a hire changes, so the rent list reloads
  const changed = useCallback(() => setVersion((v) => v + 1), [])
  return (
    <section>
      <h1>Vehicle Master</h1>
      <div className="tabs" role="group" aria-label="Vehicle views">
        {TABS.map(([key, label]) => (
          <button key={key} aria-pressed={tab === key} className={tab === key ? 'primary' : ''} onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      {tab === 'list' ? <DataTable key="vehicles" screen={SCREENS.vehicles} sub />
        : tab === 'fuel' ? <FuelAndKm />
        : tab === 'month' ? <HireMonth />
          : (
            <>
              <DataTable key="hires" screen={SCREENS.hires} onChanged={changed} sub />
              <PayPanel kind="rent" version={version} />
            </>
          )}
    </section>
  )
}

/** Per vehicle: the last meter reading, and for a vehicle whose fuel is tracked the average and fuel left. */
function FuelAndKm() {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { api<Row[]>('fuel/vehicles').then(setRows).catch((e) => setError(e.message)) }, [])
  if (error) return <p className="error">{error}</p>
  if (!rows) return <p className="muted">Loading…</p>
  const num = (v: number | null | undefined, unit = '') => (v === null || v === undefined ? '' : `${v.toLocaleString('en-IN')}${unit}`)
  return (
    <div className="panel">
      <p className="muted">Km comes from the Vehicle Register readings, fuel from the fuel expenses. To track a vehicle's fuel,
        fill its tank size, fuel at start and fuel start date on the Vehicle list (Edit). The average comes from two
        "Tank filled to full" fills; before that it is rough, and fuel left is not known yet.
        The day by day figures are in Reports, "Vehicle km and fuel".</p>
      <div className="table-wrap">
        <table className="fuel-km">
          <thead>
            <tr><th>Type</th><th>Vehicle no.</th><th>Model</th><th className="num">Last km</th><th>Fuel tracked</th>
              <th className="num">Tank (L)</th><th className="num">Expected km/L</th><th className="num">Average km/L (approx)</th><th className="num">Fuel left (approx L)</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.vehicle_id}>
                <td data-label="Type">{r.wheels}</td>
                <td data-label="Vehicle no.">{r.vehicle_no}</td>
                <td data-label="Model">{r.model}</td>
                <td data-label="Last km" className="num">{num(r.last_km)}{r.open_trip && <small className="bad"> trip open</small>}</td>
                <td data-label="Fuel tracked">{r.tracked ? 'Yes' : r.no_fuel_tracking ? 'No (not tracked)' : 'No'}</td>
                <td data-label="Tank (L)" className="num">{num(r.tank_litres)}</td>
                <td data-label="Expected km/L" className="num">{num(r.expected_kmpl)}</td>
                <td data-label="Average km/L (approx)" className="num">{num(r.average)}{r.rough && ' (rough)'}</td>
                <td data-label="Fuel left (approx L)" className="num">{r.tracked && r.fuel_left === null ? 'not known yet' : num(r.fuel_left)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
