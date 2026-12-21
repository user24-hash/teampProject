import { Fragment, ReactNode, useEffect, useState } from 'react'
import DataTable from './DataTable'
import Attendance from './pages/Attendance'
import VehicleMaster from './pages/VehicleMaster'
import VehicleStatus from './pages/VehicleStatus'
import ReturnReminder from './ReturnReminder'
import History from './pages/History'
import Money from './pages/Money'
import PoView from './pages/PoView'
import Reports from './pages/Reports'
import Summary from './pages/Summary'
import { SCREENS } from './screens'

/** Arrivals and departures share one menu item; each keeps its own address for the dashboard links. */
function Guests({ view }: { view: 'arrivals' | 'departures' }) {
  const button = (to: typeof view, label: string) => (
    <button aria-pressed={view === to} className={view === to ? 'primary' : ''} onClick={() => { window.location.hash = `#/${to}` }}>{label}</button>
  )
  return (
    <>
      <div className="tabs" role="group" aria-label="Arrivals or departures">
        {button('arrivals', 'Arrivals')}{button('departures', 'Departures')}
      </div>
      {/* key: each list starts fresh, with its own filters */}
      <DataTable key={view} screen={SCREENS[view]} />
    </>
  )
}

const PAGES: [string, string, () => ReactNode][] = [
  ['summary', 'Dashboard', () => <Summary />],
  ['arrivals', 'Guest Travel', () => <Guests view="arrivals" />],
  ['departures', '', () => <Guests view="departures" />], // no menu item: reached by the switch
  ['demos', 'Demo Sessions', () => <DataTable screen={SCREENS.demos} />],
  ['status', 'Vehicle Status', () => <VehicleStatus />],
  ['expenses', '', () => <Money />], // no menu item: the first tab of Money
  ['money', 'Money & Expenses', () => <Money />],
  ['po', '', () => <PoView />], // no menu item: opened from a PO on the Money screen
  ['categories', 'Expense Header Master', () => <DataTable screen={SCREENS.categories} />],
  ['departments', 'Department Master', () => <DataTable screen={SCREENS.departments} />],
  ['vehicles', 'Vehicle Master', () => <VehicleMaster key="list" start="list" />],
  ['drivers', 'Drivers Master', () => <DataTable screen={SCREENS.drivers} />],
  ['register', 'Vehicle Register', () => <DataTable screen={SCREENS.register} />],
  ['hires', '', () => <VehicleMaster key="rent" start="rent" />], // no menu item: a tab of Vehicle Master
  ['attendance', 'Attendance', () => <Attendance />],
  ['plan', 'Action Plan', () => (<><DataTable screen={SCREENS.plan} /><DataTable screen={SCREENS.locations} sub /></>)],
  ['reports', 'Reports', () => <Reports />],
  ['history', 'History', () => <History />],
]

// The order of the side menu; the titles come from PAGES.
const MENU: [string, string[]][] = [
  ['', ['summary']],
  ['Daily work', ['arrivals', 'demos', 'status', 'register', 'attendance', 'money']],
  ['Masters', ['vehicles', 'drivers', 'categories', 'departments']],
  ['Other', ['plan', 'reports', 'history']],
]
const titleOf = (key: string) => PAGES.find(([k]) => k === key)![1]

const current = () => window.location.hash.replace('#/', '') || 'summary'

export default function App() {
  const [page, setPage] = useState(current)
  const [closed, setClosed] = useState(() => localStorage.getItem('menu-closed') === 'yes')
  const toggle = () => {
    localStorage.setItem('menu-closed', closed ? 'no' : 'yes')
    setClosed(!closed)
  }
  useEffect(() => {
    const onHash = () => setPage(current())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const [key, , render] = PAGES.find(([k]) => k === page.split('/')[0]) ?? PAGES[0]
  const menu = key === 'departures' ? 'arrivals' : key === 'po' || key === 'expenses' ? 'money' : key === 'hires' ? 'vehicles' : key
  // On a narrow screen the menu slides sideways; keep the open page in view.
  useEffect(() => { document.querySelector('nav a.on')?.scrollIntoView({ block: 'nearest', inline: 'center' }) }, [key])
  return (
    <>
    <ReturnReminder />
    <header className="topbar">
      <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
        <g stroke="#f2b233" strokeWidth="2" strokeLinecap="round">
          <path d="M13 1.5V5M13 21v3.5M1.5 13H5M21 13h3.5M4.9 4.9l2.4 2.4M18.7 18.7l2.4 2.4M4.9 21.1l2.4-2.4M18.7 7.3l2.4-2.4" />
        </g>
        <circle cx="13" cy="13" r="5.5" fill="#f2b233" />
      </svg>
      <b>SUN TO HUMAN</b>
      <span className="place">STH PROGRAM 2026-27 · VEHICLE MANAGEMENT</span>
    </header>
    <div className={closed ? 'layout closed' : 'layout'}>
      <nav>
        <div className="menu-head">
          <strong>VEHICLE DEPT</strong>
          <button aria-expanded={!closed} aria-label={closed ? 'Show menu' : 'Hide menu'} title={closed ? 'Show menu' : 'Hide menu'}
            onClick={toggle}>{closed ? '☰' : '«'}</button>
        </div>
        {MENU.map(([group, keys]) => (
          <Fragment key={group}>
            {group && <span className="group">{group}</span>}
            {keys.map((k) => <a key={k} href={`#/${k}`} className={k === menu ? 'on' : ''}>{titleOf(k)}</a>)}
          </Fragment>
        ))}
      </nav>
      {/* key: each page starts fresh, with its own filters */}
      <main key={menu}>{render()}</main>
    </div>
    </>
  )
}
