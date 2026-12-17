import { useEffect, useState } from 'react'
import { api, copyText, rupees, showDate, showTime, todayIso } from '../api'
import DateBox from '../DateBox'
import StartImport from '../ImportDialog'
import { LanguageSwitch } from '../MessageDialog'
import { clock, Lang, longDate } from '../messages'
import { STATUSES } from './Attendance'
import { Card } from './Money'

/** Labelled bars: every value is written beside its bar, so the chart is also the table. */
function Bars({ title, rows }: { title: string; rows: [string, number][] }) {
  const most = Math.max(...rows.map((r) => r[1]), 1)
  return (
    <div className="panel">
      <h2>{title}</h2>
      {!rows.length && <p className="muted">No spending yet.</p>}
      <div className="bars">
        {rows.map(([label, value]) => (
          <div key={label} title={`${label}: ${rupees(value)}`}>
            <span>{label}</span>
            <i><b style={{ width: `${(100 * value) / most}%` }} /></i>
            <em>{rupees(value)}</em>
          </div>
        ))}
      </div>
    </div>
  )
}

/** Department spending with its own date range; the figures come from the "Spend by department" report. */
function Departments() {
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [tables, setTables] = useState<{ rows: any[][]; total: any[] | null }[] | null>(null)
  const [error, setError] = useState('')
  const query = new URLSearchParams(Object.entries({ start: from, end: to }).filter(([, v]) => v)).toString()
  useEffect(() => {
    let latest = true
    api(`reports/spend-by-department?${query}`)
      .then((r) => { if (latest) { setTables(r.tables); setError('') } })
      .catch((e) => latest && setError(e.message))
    return () => { latest = false }
  }, [query])
  const [totals, detail] = tables ?? [{ rows: [], total: null }, { rows: [], total: null }]
  return (
    <div className="by-department-dash">
      <h3>Spending by department</h3>
      <div className="filters">
        <label>From <DateBox value={from} onChange={setFrom} /></label>
        <label>To <DateBox value={to} onChange={setTo} /></label>
        <span className="muted">Empty means all dates.</span>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="two">
        <Bars title="Spend by department" rows={totals.rows.map((r) => [r[0], r[2]] as [string, number])} />
        <div className="panel">
          <h2>Department and header</h2>
          {!detail.rows.length && <p className="muted">No spending yet.</p>}
          {detail.rows.length > 0 && (
            <table className="log">
              <thead><tr><th>Department</th><th>Header</th><th className="num">Entries</th><th className="num">Amount</th></tr></thead>
              <tbody>
                {detail.rows.map((r, i) => (
                  <tr key={i}><td>{r[0]}</td><td>{r[1]}</td><td className="num">{r[2]}</td><td className="num">{rupees(r[3])}</td></tr>
                ))}
              </tbody>
              {detail.total && (
                <tfoot><tr><td colSpan={2}>Total</td><td className="num">{detail.total[2]}</td><td className="num">{rupees(detail.total[3])}</td></tr></tfoot>
              )}
            </table>
          )}
        </div>
      </div>
    </div>
  )
}

function Vehicles({ info, day, onDay }: { info: any; day: string; onDay: (d: string) => void }) {
  return (
    <div className="panel">
      <h2>Vehicles: total and allocated</h2>
      <p><label>Day <DateBox value={day} onChange={onDay} /></label></p>
      <table className="log">
        <thead>
          <tr><th>Type</th><th className="num">Total</th><th className="num">With a driver</th><th className="num">Given to teams</th>
            <th className="num">On guest trips and demos</th><th className="num">Free</th><th className="num">Whole action plan</th></tr>
        </thead>
        <tbody>
          {info.rows.map((r: any) => (
            <tr key={r.type}>
              <td data-label="Type">{r.type}</td>
              <td data-label="Total" className="num">{r.total}</td>
              <td data-label="With a driver" className="num">{r.with_driver}</td>
              <td data-label="Given to teams" className="num">{r.teams}</td>
              <td data-label="On guest trips and demos" className="num">{r.guests}</td>
              <td data-label="Free" className="num"><b className={r.free < 0 ? 'bad' : ''}>{r.free < 0 ? `Short by ${-r.free}` : r.free}</b></td>
              <td data-label="Whole action plan" className="num">{r.whole_plan}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">
        Given to teams: vehicles in the Action Plan for teams present on this day{info.buses ? ` (plus ${info.buses} bus)` : ''}.
        On guest trips and demos: different cars entered on that day's arrivals, departures and demo sessions.
      </p>
      <h3>Guest trips and demos on this day ({info.trips.length})</h3>
      {!info.trips.length && <p className="muted">None.</p>}
      <ul>
        {info.trips.map((t: any, i: number) => (
          <li key={i}>{showTime(t.time) || '--:--'} {t.direction}: {t.guest} · {t.car || <b className="bad">No car</b>}{t.driver && ` · ${t.driver}`}</li>
        ))}
      </ul>
    </div>
  )
}

function Drivers({ info }: { info: any }) {
  return (
    <div className="panel">
      <h2>Driver attendance today</h2>
      <div className="tiles">
        {STATUSES.map((s) => <div key={s}><span>{s}</span><b>{info.counts[s]}</b></div>)}
        <div><span>Not marked</span><b className={info.not_marked ? 'bad' : ''}>{info.not_marked}</b></div>
      </div>
      {info.away.length > 0 && <p>Away: {info.away.map((a: any) => `${a.name} (${a.status.toLowerCase()})`).join(', ')}</p>}
      {info.clashes.map((c: string) => <p key={c} className="bad">Needs another driver: {c}</p>)}
      <p><a href="#/attendance">Mark attendance</a> · {info.total} active drivers</p>
    </div>
  )
}

function shareText(s: any, lang: Lang): string {
  const hi = lang === 'hi'
  const m = s.money
  const line = (t: any) =>
    `• ${clock(t.time, lang)} ${longDate(t.date, lang)} – ${t.guest}${t.count > 1 ? ` (${t.count})` : ''} – ${t.place || '?'} – ` +
    (t.car ? `${hi ? 'गाड़ी' : 'Car'} ${t.car}${t.driver ? ` (${t.driver})` : ''}` : hi ? '*गाड़ी तय नहीं*' : '*NO CAR YET*')
  const iso = todayIso()
  return [
    `*STH ${hi ? 'वाहन व्यवस्था' : 'Vehicle Management'} – ${longDate(iso, lang)}*`,
    '',
    `💰 ${hi ? 'अग्रिम' : 'Advance'}: ${rupees(m.advance)} | ${hi ? 'खर्च' : 'Spent'}: ${rupees(m.spent)} | ${hi ? 'शेष' : 'Balance'}: *${rupees(m.balance)}*`,
    `${hi ? 'PO में' : 'Billed (PO)'}: ${rupees(m.billed)} | ${hi ? 'PO बाकी' : 'Not billed yet'}: ${rupees(m.unbilled)}`,
    `🧑‍✈️ ${hi ? 'ड्राइवर उपस्थित' : 'Drivers present'}: ${s.attendance.counts.Present}/${s.attendance.total}` +
      (s.attendance.not_marked ? ` (${s.attendance.not_marked} ${hi ? 'की हाज़िरी बाकी' : 'not marked'})` : ''),
    '',
    `🚉 *${hi ? 'आगमन – अगले 48 घंटे' : 'Arrivals – next 48 hours'}:* ${s.arrivals.length || (hi ? 'कोई नहीं' : 'none')}`,
    ...s.arrivals.map(line),
    '',
    `🚗 *${hi ? 'प्रस्थान – अगले 48 घंटे' : 'Departures – next 48 hours'}:* ${s.departures.length || (hi ? 'कोई नहीं' : 'none')}`,
    ...s.departures.map(line),
  ].join('\n')
}

function Trips({ title, trips }: { title: string; trips: any[] }) {
  return (
    <div className="panel">
      <h2>{title}</h2>
      {!trips.length && <p className="muted">None in the next 48 hours.</p>}
      {trips.length > 0 && (
        <table>
          <thead><tr><th>When</th><th>Guest</th><th>Place</th><th>Car</th><th>Driver</th></tr></thead>
          <tbody>
            {trips.map((t, i) => (
              <tr key={i} className={t.car ? '' : 'warn'}>
                <td data-label="When">{showDate(t.date)} {showTime(t.time)}</td>
                <td data-label="Guest">{t.guest}{t.count > 1 ? ` (${t.count})` : ''}</td>
                <td data-label="Place">{t.place}</td>
                <td data-label="Car">{t.car || <b className="bad">No car</b>}</td>
                <td data-label="Driver">{t.driver}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export default function Summary() {
  const [s, setS] = useState<any>(null)
  const [error, setError] = useState('')
  const [lang, setLang] = useState<Lang>('en')
  const [done, setDone] = useState('')
  const [showAll, setShowAll] = useState(false)
  const [day, setDay] = useState(todayIso)
  useEffect(() => {
    let latest = true
    api(`summary${day ? `?day=${day}` : ''}`)
      .then((r) => { if (latest) { setS(r); setError('') } })
      .catch((e) => latest && setError(e.message))
    return () => { latest = false }
  }, [day])
  if (!s) return error ? <p className="error">{error}</p> : <p className="muted">Loading…</p>
  const m = s.money
  // Money, stay and vehicle problems first; the long list of trips with no car after them.
  const attention: string[][] = [...s.attention].sort((a, b) => Number(a[1] === 'Guests') - Number(b[1] === 'Guests'))
  const shown = showAll ? attention : attention.slice(0, 5)
  return (
    <section>
      <div className="toolbar">
        <h1>Dashboard</h1>
        <LanguageSwitch lang={lang} onChange={(l) => { setLang(l); setDone('') }} />
        <button onClick={async () => setDone((await copyText(shareText(s, lang))) ? 'Copied. Paste it in WhatsApp.' : 'Could not copy.')}>
          Copy summary
        </button>
        <span className="muted">{done}</span>
      </div>
      <StartImport />
      {error && <p className="error">Could not refresh, so these figures may be old. {error}</p>}
      <h3>Money</h3>
      <div className="cards">
        <Card label="Balance in hand" value={rupees(m.balance)} tone={m.balance < 0 ? 'bad' : 'ok'}
          note={m.runs_out_on ? `May run out on ${showDate(m.runs_out_on)}` : undefined} />
        <Card label="Advance received" value={rupees(m.advance)} />
        <Card label="Total spent" value={rupees(m.spent)} note={`Today ${rupees(m.spent_today)} · average ${rupees(m.average_per_day)} a day`} />
        <Card label="Billed (PO)" value={rupees(m.billed)} />
        <Card label="Not billed yet" value={rupees(m.unbilled)} />
      </div>
      <div className="two">
        <Bars title="Spending by header" rows={s.spend.by_category} />
        <Bars title="Spending by day (last 10 days with spending)"
          rows={s.spend.by_day.map(([d, v]: [string, number]) => [showDate(d), v])} />
      </div>
      <Departments />
      <div className="two">
        <div className="panel">
          <h2>Work to be done</h2>
          {!s.work.length && <p className="muted">Nothing open.</p>}
          <ul className="work">
            {s.work.map((w: any) => (
              <li key={w.label}>
                <a href={`#/${w.page}`}>{w.label}</a>
                <span>{w.amount !== null && <em>{rupees(w.amount)}</em>}<b>{w.count}</b></span>
              </li>
            ))}
          </ul>
        </div>
        <Drivers info={s.attendance} />
      </div>
      <Vehicles info={s.vehicle_day} day={day} onDay={setDay} />
      <div className="cards">
        <Card label="Pending guest trips" value={s.pending_trips} />
        <Card label="Trips with no car" value={s.no_car} tone={s.no_car ? 'bad' : 'ok'} />
        <Card label="Vehicles" value={s.vehicles.two + s.vehicles.four} note={`${s.vehicles.four} four-wheelers · ${s.vehicles.two} two-wheelers`} />
        <Card label="Team members" value={s.team_members} note={`Need ${s.needed.four} 4W · ${s.needed.two} 2W · ${s.needed.bus} bus`} />
      </div>
      <Trips title="Arrivals in the next 48 hours" trips={s.arrivals} />
      <Trips title="Departures in the next 48 hours" trips={s.departures} />
      <div className="panel">
        <h2>Needs attention</h2>
        {!s.attention.length && <p className="muted">Nothing urgent.</p>}
        <ul className="attention">{shown.map((c, i) => <li key={i}><b>{c[1]}:</b> {c[2]}</li>)}</ul>
        {attention.length > 5 && (
          <button onClick={() => setShowAll(!showAll)}>{showAll ? 'Show fewer' : `Show all ${attention.length}`}</button>
        )}
        {s.to_check > 0 && <p><a href="#/reports/checks">{s.to_check} more things to check in the Checks report</a></p>}
      </div>
    </section>
  )
}
