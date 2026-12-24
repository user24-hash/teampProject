import { useEffect, useState } from 'react'
import { api, copyText, Row, rupees, showDate, showTime, todayIso } from '../api'
import DateBox from '../DateBox'
import StartImport from '../ImportDialog'
import { LanguageSwitch } from '../MessageDialog'
import { clock, Lang, longDate } from '../messages'
import { STATUSES } from './Attendance'
import { Card } from './Money'
import { FUEL_RULE, fuelLines } from '../fuelSummary'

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

/** Km and fuel per vehicle, with a vehicle search and a date range; day by day when one vehicle is found. */
function VehicleKmFuel() {
  const [find, setFind] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [data, setData] = useState<{ vehicles: Row[]; names: string[]; days: Row[]; trips: Row[]; vehicle: string | null
    totals: Row } | null>(null)
  const [error, setError] = useState('')
  const query = new URLSearchParams(Object.entries({ start: from, end: to, vehicle: find.trim() }).filter(([, v]) => v)).toString()
  useEffect(() => {
    let latest = true
    api(`fuel/summary?${query}`)
      .then((r) => { if (latest) { setData(r); setError('') } })
      .catch((e) => latest && setError(e.message))
    return () => { latest = false }
  }, [query])
  const num = (v: number | null | undefined) => (v === null || v === undefined ? '' : v.toLocaleString('en-IN'))
  // km read off the meter, and "+ ≈20" for trips with only an approx km (no readings)
  const kmText = (k: number, approx?: number) => `${num(k)}${approx ? ` + ≈${num(approx)}` : ''}`
  return (
    <div className="vehicle-km-fuel">
      <h3>Vehicle km and fuel</h3>
      <div className="filters">
        <label>Search vehicle <input type="search" list="km-vehicles" value={find} placeholder="Number or model"
          onChange={(e) => setFind(e.target.value)} /></label>
        <datalist id="km-vehicles">{data?.names.map((n) => <option key={n} value={n} />)}</datalist>
        <label>From <DateBox value={from} onChange={setFrom} /></label>
        <label>To <DateBox value={to} onChange={setTo} /></label>
        <span className="muted">Empty means all dates.</span>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="panel">
        {data && !data.names.length && <p className="muted">No km readings yet. Enter opening and closing km in the Vehicle Register.</p>}
        {data && data.names.length > 0 && !data.vehicles.length && <p className="muted">No vehicle matches the search.</p>}
        {data && data.vehicles.length > 0 && (
          <div className="table-wrap">
            <table className="log km-vehicles">
              <thead>
                <tr><th>Vehicle no.</th><th>Model</th><th className="num">Km run</th><th className="num">Fuel filled (L)</th>
                  <th className="num">Fuel ₹</th><th className="num">Average km/L (approx, all time)</th><th className="num">₹ per km</th>
                  <th className="num">Fuel left now (approx L)</th><th className="num">Expected km/L</th>
                  <th className="num">Expected fuel (L)</th><th className="num">Actual used (approx L)</th>
                  <th className="num">Difference</th><th>Note</th></tr>
              </thead>
              <tbody>
                {data.vehicles.map((r) => (
                  <tr key={r.vehicle_no}>
                    <td data-label="Vehicle no.">{r.vehicle_no}</td><td data-label="Model">{r.model}</td>
                    <td data-label="Km run" className="num">{kmText(r.km, r.approx_km)}</td>
                    <td data-label="Fuel filled (L)" className="num">{num(r.litres)}</td>
                    <td data-label="Fuel ₹" className="num">{num(r.rupees)}</td>
                    <td data-label="Average km/L (approx, all time)" className="num">{num(r.average)}</td>
                    <td data-label="₹ per km" className="num">{num(r.per_km)}</td>
                    <td data-label="Fuel left now (approx L)" className="num">{num(r.fuel_left)}</td>
                    <td data-label="Expected km/L" className="num">{num(r.expected_kmpl)}</td>
                    <td data-label="Expected fuel (L)" className="num">{num(r.expected_all)}</td>
                    <td data-label="Actual used (approx L)" className="num">{num(r.compare?.actual)}</td>
                    <td data-label="Difference" className={`num ${r.compare?.over ? 'bad' : ''}`}>{difference(r.compare)}</td>
                    <td data-label="Note" className="muted">{r.note}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot><tr><td colSpan={2}>Total</td><td className="num">{kmText(data.totals.km, data.totals.approx_km)}</td>
                <td className="num">{num(data.totals.litres)}</td><td className="num">{num(data.totals.rupees)}</td>
                <td colSpan={4} /><td className="num">{num(data.totals.expected_all)}</td>
                <td className="num">{num(data.totals.compare?.actual)}</td>
                <td className={`num ${data.totals.compare?.over ? 'bad' : ''}`}>{difference(data.totals.compare)}</td><td /></tr></tfoot>
            </table>
          </div>
        )}
        {data && data.vehicles.length > 0 && (
          <p className="muted">Average, fuel used and fuel left are estimates. They get more accurate with every
            "Tank filled to full" bill.</p>
        )}
        {data && data.vehicles.length > 1 && <p className="muted">Search one vehicle to see its day by day figures.</p>}
        {data?.vehicle && (
          <>
            <h2>Day by day: {data.vehicle}</h2>
            {!data.days.length && <p className="muted">Nothing in these dates.</p>}
            {data.days.length > 0 && (
              <div className="table-wrap">
                <table className="log km-days">
                  <thead>
                    <tr><th>Date</th><th className="num">Opening km</th><th className="num">Closing km</th><th className="num">Km run</th>
                      <th className="num">Fuel filled (L)</th><th className="num">Fuel ₹</th><th className="num">Fuel used (approx L)</th>
                      <th className="num">Fuel left (approx L)</th><th className="num">Expected (L)</th></tr>
                  </thead>
                  <tbody>
                    {data.days.map((d) => (
                      <tr key={d.date}>
                        <td data-label="Date">{showDate(d.date)}</td>
                        <td data-label="Opening km" className="num">{num(d.opening)}</td>
                        <td data-label="Closing km" className="num">{num(d.closing)}</td>
                        <td data-label="Km run" className="num">{kmText(d.km, d.approx_km)}</td>
                        <td data-label="Fuel filled (L)" className="num">{num(d.litres)}</td>
                        <td data-label="Fuel ₹" className="num">{num(d.rupees)}</td>
                        <td data-label="Fuel used (approx L)" className="num">{num(d.used)}</td>
                        <td data-label="Fuel left (approx L)" className="num">{num(d.left)}</td>
                        <td data-label="Expected (L)" className="num">{num(d.expected)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {data.trips.length > 0 && (
              <>
                <h2>Trips: {data.vehicle}</h2>
                <p className="muted">{FUEL_RULE}</p>
                <div className="table-wrap">
                  <table className="log km-trips">
                    <thead>
                      <tr><th>Date</th><th>Time</th><th>Name</th><th className="num">Opening km</th><th className="num">Closing km</th>
                        <th className="num">Km</th><th className="num">Opening fuel</th><th className="num">Refuels</th>
                        <th className="num">Closing fuel</th><th>Fuel on this trip</th></tr>
                    </thead>
                    <tbody>
                      {data.trips.map((t) => (
                        <tr key={t.id} className={t.over ? 'warn' : ''}>
                          <td data-label="Date">{showDate(t.date)}</td><td data-label="Time">{t.time}</td>
                          <td data-label="Name">{t.person}</td>
                          <td data-label="Opening km" className="num">{num(t.opening_km)}</td>
                          <td data-label="Closing km" className="num">{num(t.closing_km)}</td>
                          <td data-label="Km" className="num">{t.approx ? `≈${num(t.km)}` : num(t.km)}</td>
                          <td data-label="Opening fuel" className="num">{num(t.opening_fuel)}</td>
                          <td data-label="Refuels" className="num">{num(t.refuels)}</td>
                          <td data-label="Closing fuel" className="num">{num(t.closing_fuel)}</td>
                          <td data-label="Fuel on this trip" className={`fuel-lines ${t.over ? 'bad' : ''}`}>
                            {t.approx ? <div className="muted">approx km only (no meter readings)</div>
                              : fuelLines({ openingKm: t.opening_km, closingKm: t.closing_km, openingFuel: t.opening_fuel,
                                refuels: t.refuels, closingFuel: t.closing_fuel, expectedKmpl: data.vehicles[0]?.expected_kmpl })
                                .map((line) => <div key={line}>{line}</div>)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}
      </div>
    </div>
  )
}

/** "+0.53 L (+20%)": the difference of fuel used from expected, blank when one of them is not known. */
function difference(c?: { diff?: number | null; pct?: number | null } | null) {
  if (!c || c.diff === null || c.diff === undefined) return ''
  const sign = (n: number) => (n >= 0 ? '+' : '')
  return `${sign(c.diff)}${c.diff.toLocaleString('en-IN')} L${c.pct !== null && c.pct !== undefined ? ` (${sign(c.pct)}${c.pct}%)` : ''}`
}

function Vehicles({ info, day, onDay }: { info: any; day: string; onDay: (d: string) => void }) {
  return (
    <div className="panel">
      <h2>Vehicles: total and allocated</h2>
      <p><label>Day <DateBox value={day} onChange={onDay} /></label></p>
      <table className="log">
        <thead>
          <tr><th>Type</th><th className="num">Total</th><th className="num">With a driver</th><th className="num">Given to teams</th>
            <th className="num">On guest trips and demos</th><th className="num">With staff (register)</th><th className="num">Free</th><th className="num">Whole action plan</th></tr>
        </thead>
        <tbody>
          {info.rows.map((r: any) => (
            <tr key={r.type}>
              <td data-label="Type">{r.type}</td>
              <td data-label="Total" className="num">{r.total}</td>
              <td data-label="With a driver" className="num">{r.with_driver}</td>
              <td data-label="Given to teams" className="num">{r.teams}</td>
              <td data-label="On guest trips and demos" className="num">{r.guests}</td>
              <td data-label="With staff (register)" className="num">{r.staff}</td>
              <td data-label="Free" className="num"><b className={r.free < 0 ? 'bad' : ''}>{r.free < 0 ? `Short by ${-r.free}` : r.free}</b></td>
              <td data-label="Whole action plan" className="num">{r.whole_plan}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">
        Given to teams: vehicles in the Action Plan for teams present on this day{info.buses ? ` (plus ${info.buses} bus)` : ''}.
        On guest trips and demos: different cars entered on that day's arrivals, departures and demo sessions.
        With staff: given out on the Vehicle Register and not returned by then.
      </p>
      <h3>Trips by department</h3>
      {!info.departments.length && <p className="muted">No Vehicle Register trip on this day.</p>}
      {!!info.departments.length && (
        <table className="log by-department-vehicles">
          <thead>
            <tr><th>Department</th><th className="num">4W trips</th><th className="num">2W trips</th><th className="num">All trips</th>
              <th className="num">Km run</th></tr>
          </thead>
          <tbody>
            {info.departments.map((r: any[]) => (
              <tr key={r[0]}>
                <td data-label="Department">{r[0]}</td><td data-label="4W trips" className="num">{r[1]}</td>
                <td data-label="2W trips" className="num">{r[2]}</td><td data-label="All trips" className="num">{r[3]}</td>
                <td data-label="Km run" className="num">{r[4].toLocaleString('en-IN')}</td>
              </tr>
            ))}
          </tbody>
          <tfoot><tr><td>Total</td>{[1, 2, 3, 4].map((i) => (
            <td key={i} className="num">{Math.round(info.departments.reduce((sum: number, r: any[]) => sum + r[i], 0) * 100) / 100}</td>))}</tr></tfoot>
        </table>
      )}
      <p className="muted">From the Department entered on each Vehicle Register trip of this day.</p>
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
      <VehicleKmFuel />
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
