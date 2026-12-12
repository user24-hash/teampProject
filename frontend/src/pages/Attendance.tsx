import { useState } from 'react'
import PayPanel from '../PayPanel'
import MonthRecord from './MonthRecord'

export const STATUSES = ['Present', 'Half day', 'Leave', 'Absent']
export const SHORT: Record<string, string> = { Present: 'P', 'Half day': '½', Leave: 'L', Absent: 'A' }
/** The key that marks each status in the month grid. */
export const KEYS: Record<string, string> = { p: 'Present', h: 'Half day', l: 'Leave', a: 'Absent' }
const TABS = [['month', 'Month record'], ['salary', 'Salary']] as const

export default function Attendance() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('month')
  return (
    <section>
      <div className="toolbar">
        <h1>Driver attendance</h1>
        <a className="button excel" href={`/api/reports/attendance.xlsx`}>⬇ Export to Excel</a>
      </div>
      <div className="tabs" role="group" aria-label="Attendance views">
        {TABS.map(([key, label]) => (
          <button key={key} aria-pressed={tab === key} className={tab === key ? 'primary' : ''} onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      {tab === 'month' ? <MonthRecord /> : <PayPanel kind="salary" version={tab} />}
    </section>
  )
}
