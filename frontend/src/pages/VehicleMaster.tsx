import { useCallback, useState } from 'react'
import DataTable from '../DataTable'
import PayPanel from '../PayPanel'
import { SCREENS } from '../screens'
import HireMonth from './HireMonth'

const TABS = [['list', 'Vehicle list'], ['month', 'Month record'], ['rent', 'Hire and rent']] as const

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
