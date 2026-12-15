/** Demo sessions: the warnings on a row and the WhatsApp message for the driver. */
import { Row, todayIso } from './api'

export function hourBefore(time: string): string {
  if (!time || time < '01:00') return ''
  return `${String(Number(time.slice(0, 2)) - 1).padStart(2, '0')}${time.slice(2, 5)}`
}

/** A driver of a pending demo who is away. Double booking is refused by the server. */
export function demoWarnings(demo: Row, marks: Row[], drivers: Row[]): string[] {
  if (demo.status !== 'Pending') return []
  const mark = marks.find((m) => m.date === demo.date && m.driver_id === demo.driver_id)
  if (!mark || (mark.status !== 'Leave' && mark.status !== 'Absent')) return []
  return [`Driver away: ${drivers.find((d) => d.id === demo.driver_id)?.name} is marked ${mark.status.toLowerCase()}`]
}

/** MH21BF5859 -> MH 21 BF 5859 */
const plate = (no: string) => no.match(/^([A-Z]{2})(\d{2})([A-Z]*)(\d{4})$/)?.slice(1).filter(Boolean).join(' ') ?? no

/** "INNOVA" -> "Innova"; short codes such as EV, CD or DLX stay as they are. */
const words = (text: string) =>
  text.replace(/[A-Z]+/g, (w) => (w.length <= 2 || !/[AEIOUY]/.test(w) ? w : w[0] + w.slice(1).toLowerCase()))

const clock = (time: string) => {
  const hour = Number(time.slice(0, 2))
  return `${String(hour % 12 || 12).padStart(2, '0')}:${time.slice(3, 5)} ${hour < 12 ? 'AM' : 'PM'}`
}

/** 2026-12-13 -> 13/12/2026 */
const slashes = (iso: string) => iso.slice(0, 10).split('-').reverse().join('/')

/** TODAY or TOMORROW for those days, nothing for any other. */
export function dayWord(iso: string, today = todayIso()): string {
  if (iso === today) return 'TODAY'
  const next = new Date(`${today}T12:00:00`)
  next.setDate(next.getDate() + 1)
  const tomorrow = [next.getFullYear(), next.getMonth() + 1, next.getDate()].map((n) => String(n).padStart(2, '0')).join('-')
  return iso === tomorrow ? 'TOMORROW' : ''
}

/** EVENT / TOMORROW / Date - 13/12/2026: the event's own name first (Demo unless it says otherwise), the day word only for today and tomorrow, then the date. */
export function heading(demo: Row, cancelled = false, today = todayIso()): string {
  const event = String(demo.event_type || 'Demo').trim().toUpperCase()
  return [cancelled ? `${event} CANCELLED` : event, dayWord(demo.date, today), `Date - ${slashes(demo.date)}`].filter(Boolean).join('\n')
}

/** Every line comes from a box of this demo (or its driver and vehicle); an empty box leaves its line out. */
function block(demo: Row, vehicles: Row[], driver?: Row): string {
  const vehicle = vehicles.find((v) => v.id === demo.vehicle_id)
  return [
    demo.location && `Event / Location : ${demo.location}`,
    demo.sampark_sutra && `Sampark Sutra : ${demo.sampark_sutra}`,
    demo.lead_by && `Lead by : ${demo.lead_by}`,
    demo.team_person && `Team lead person : ${demo.team_person}`,
    demo.team_phone && `Mo. no : ${demo.team_phone}`,
    demo.pickup_place && `Pickup - ${demo.pickup_place}`,
    demo.pickup_time && `Time - ${clock(demo.pickup_time)}`,
    vehicle && `${plate(vehicle.vehicle_no)} ${words(vehicle.model)}`.trim(),
    driver && `Driver - ${words(driver.name)}`,
    driver?.phone && `Mo.no. ${driver.phone}`,
  ].filter(Boolean).join('\n')
}

/** The message for this one demo only (a cancelled one says so in its heading). */
export function demoMessage(demo: Row, vehicles: Row[], drivers: Row[]): string {
  const driver = drivers.find((d) => d.id === demo.driver_id)
  return [heading(demo, demo.status === 'Cancelled'), block(demo, vehicles, driver)].join('\n\n')
}
