/** Demo sessions: the warnings on a row and the WhatsApp message for the driver. */
import { Row, showDate } from './api'

const when = (demo: Row): string => demo.pickup_time || demo.start_time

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

function block(demo: Row, number: string, vehicles: Row[], driver?: Row): string {
  const vehicle = vehicles.find((v) => v.id === demo.vehicle_id)
  return [
    `${number}${demo.team_person}`.trim(),
    demo.team_phone && `Mo. ${demo.team_phone}`,
    demo.lead_by,
    demo.pickup_place && `Pickup - ${demo.pickup_place}`,
    demo.pickup_time && `Time - ${clock(demo.pickup_time)}`,
    vehicle && `${plate(vehicle.vehicle_no)} ${words(vehicle.model)}`.trim(),
    driver && `Driver - ${words(driver.name)}`,
    driver?.phone && `Mo.no. ${driver.phone}`,
  ].filter(Boolean).join('\n')
}

/** All of this driver's demos of the day; for a cancelled demo, a message about that one only. */
export function demoMessage(demo: Row, demos: Row[], vehicles: Row[], drivers: Row[]): string {
  const driver = drivers.find((d) => d.id === demo.driver_id)
  if (demo.status === 'Cancelled') return `DEMO CANCELLED - ${showDate(demo.date)}\n\n${block(demo, '', vehicles, driver)}`
  const list = demos
    .filter((d) => d.date === demo.date && d.driver_id === demo.driver_id && d.status !== 'Cancelled')
    .sort((a, b) => when(a).localeCompare(when(b)) || a.id - b.id)
  return [`DEMO - ${showDate(demo.date)}`, ...list.map((d, i) => block(d, `${i + 1}) `, vehicles, driver))].join('\n\n')
}
