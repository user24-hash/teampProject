/** Message wording ported from the old STH Vehicle Dashboard. */
import { Row } from './api'
import { MESSAGE } from './messageConfig'

export type Lang = 'hi' | 'en'

const WEEKDAYS = ['रविवार', 'सोमवार', 'मंगलवार', 'बुधवार', 'गुरुवार', 'शुक्रवार', 'शनिवार']
const MONTHS = ['जनवरी', 'फ़रवरी', 'मार्च', 'अप्रैल', 'मई', 'जून', 'जुलाई', 'अगस्त', 'सितंबर', 'अक्टूबर', 'नवंबर', 'दिसंबर']

const toDate = (iso: string) => {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function longDate(iso: string | null | undefined, lang: Lang): string {
  if (!iso) return lang === 'hi' ? 'तारीख जल्द बताई जाएगी' : 'date to be confirmed'
  const d = toDate(iso)
  return lang === 'hi'
    ? `${WEEKDAYS[d.getDay()]}, ${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`
    : d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
}

export function clock(time: string | null | undefined, lang: Lang): string {
  if (!time) return ''
  const [h, m] = time.split(':').map(Number)
  const hm = `${h % 12 || 12}:${String(m).padStart(2, '0')}`
  if (lang === 'en') return `${hm} ${h < 12 ? 'AM' : 'PM'}`
  const part = h < 4 ? 'रात' : h < 12 ? 'सुबह' : h < 16 ? 'दोपहर' : h < 19 ? 'शाम' : 'रात'
  return `${part} ${hm} बजे`
}

const hiPlace = (s: string) =>
  s.replace(/(Railway|Rly) Station/gi, 'रेलवे स्टेशन').replace(/Airport/gi, 'एयरपोर्ट').replace(/Bus (Stand|Stop)/gi, 'बस स्टैंड')

const HI_MODE: Record<string, string> = { Flight: 'फ़्लाइट', Bus: 'बस', Train: 'ट्रेन', Road: 'कार' }
const ICON: Record<string, string> = { Flight: '✈️', Bus: '🚌', Train: '🚆', Road: '🚗' }

const tidy = (lines: (string | null)[]) =>
  lines.filter((l, i, all) => l !== null && !(l === '' && all[i - 1] === '')).join('\n').trim()
const head = (lang: Lang) => [`*${MESSAGE.event[lang]}*`, '']
const foot = (lang: Lang) => [`📞 ${MESSAGE.contactTitle[lang]}:`, ...MESSAGE.contacts.map((c) => `${c[lang]} – ${c.phone}`)]

function parts(trip: Row, lang: Lang) {
  const arrival = trip.direction === 'Arrival'
  const place = (arrival ? trip.to_place : trip.from_place) as string
  const other = (arrival ? trip.from_place : trip.to_place) as string
  const where = (s: string) => (lang === 'hi' ? hiPlace(s) : s)
  const when = longDate(trip.date, lang) + (trip.time ? `, ${clock(trip.time, lang)}` : '')
  let travel: string | null = null
  if (trip.mode) {
    const mode = lang === 'hi' ? HI_MODE[trip.mode] ?? trip.mode : trip.mode
    const link = !other ? ''
      : lang === 'hi' ? ` – ${hiPlace(other)} ${arrival ? 'से' : 'के लिए'}`
      : ` ${arrival ? 'from' : 'to'} ${other}`
    travel = `${ICON[trip.mode] ?? '🚆'} ${mode}${link}`
  }
  return { arrival, place: place ? where(place) : '', when, travel }
}

export function guestMessage(trip: Row, vehicle: Row | undefined, driver: Row | undefined, lang: Lang): string {
  const { arrival, place, when, travel } = parts(trip, lang)
  const car = vehicle ? vehicle.vehicle_no + (vehicle.model ? ` (${vehicle.model})` : '') : ''
  const who = driver ? driver.name + (driver.phone ? ` – ${driver.phone}` : '') : ''
  if (lang === 'hi') {
    const tbc = 'जल्द बताया जाएगा'
    return tidy([
      ...head('hi'), `🙏 प्रणाम ${trip.guest_name},`, '',
      arrival ? 'शिविर में आपके आगमन के लिए पिक-अप की व्यवस्था हो गई है।' : 'शिविर से आपकी आगे की यात्रा के लिए ड्रॉप की व्यवस्था हो गई है।', '',
      `📅 ${arrival ? 'आगमन' : 'प्रस्थान'}: ${when}`, travel,
      trip.ticket_no ? `🎫 टिकट: ${trip.ticket_no}` : null,
      `📍 ${arrival ? 'पिक-अप' : 'ड्रॉप'} स्थान: ${place || tbc}`,
      trip.guest_count > 1 ? `👥 मेहमान: ${trip.guest_count}` : null, '',
      `🚗 गाड़ी: ${car || tbc}`, `👤 ड्राइवर: ${who || tbc}`, '',
      arrival ? 'ड्राइवर पिक-अप स्थान पर आपका इंतज़ार करेंगे। पहुँचने पर कृपया ड्राइवर को कॉल करें।' : 'ड्राइवर आपके ठहरने के स्थान से निकलने का समय तय करने के लिए आपसे संपर्क करेंगे।',
      trip.remarks ? `नोट: ${trip.remarks}` : null, '', ...foot('hi'),
    ])
  }
  const tbc = 'will be confirmed'
  return tidy([
    ...head('en'), `🙏 Pranaam ${trip.guest_name},`, '',
    arrival ? 'Your pick-up for the Shivir has been arranged.' : 'Your drop from the Shivir for your onward journey has been arranged.', '',
    `📅 ${arrival ? 'Arrival' : 'Departure'}: ${when}`, travel,
    trip.ticket_no ? `🎫 Ticket: ${trip.ticket_no}` : null,
    `📍 ${arrival ? 'Pick-up point' : 'Drop at'}: ${place || tbc}`,
    trip.guest_count > 1 ? `👥 Guests: ${trip.guest_count}` : null, '',
    `🚗 Car: ${car || tbc}`, `👤 Driver: ${who || tbc}`, '',
    arrival ? 'The driver will be waiting at the pick-up point. Please call the driver when you arrive.' : 'The driver will contact you to confirm the pick-up time from your stay.',
    trip.remarks ? `Note: ${trip.remarks}` : null, '', ...foot('en'),
  ])
}

export function driverMessage(trip: Row, vehicle: Row | undefined, driver: Row | undefined, lang: Lang): string {
  const { arrival, place, when, travel } = parts(trip, lang)
  const car = vehicle?.vehicle_no ?? '—'
  // the driver's own name and number, so the message can be forwarded as it is (left out when no driver is set)
  const who = driver ? driver.name + (driver.phone ? ` – ${driver.phone}` : '') : ''
  if (lang === 'hi') {
    return tidy([
      ...head('hi'), `🚗 मेहमान ${arrival ? 'पिक-अप' : 'ड्रॉप'} – ${when}`, '',
      `👥 मेहमान: ${trip.guest_name}${trip.guest_count > 1 ? ` (${trip.guest_count} मेहमान)` : ''}`,
      trip.guest_phone ? `📞 मेहमान का नंबर: ${trip.guest_phone}` : null, travel,
      trip.ticket_no ? `🎫 टिकट: ${trip.ticket_no}` : null,
      `📍 ${arrival ? 'पिक-अप' : 'ड्रॉप'} स्थान: ${place || 'जल्द बताया जाएगा'}`, `🚗 गाड़ी: ${car}`,
      who ? `👤 ड्राइवर: ${who}` : null, '',
      arrival ? 'कृपया आगमन से 30 मिनट पहले पिक-अप स्थान पर पहुँचें और मेहमान के नाम का बोर्ड साथ रखें।' : 'कृपया मेहमान से निकलने का समय पक्का करें और ठहरने के स्थान पर समय से पहले पहुँचें।',
      trip.remarks ? `नोट: ${trip.remarks}` : null, '', ...foot('hi'),
    ])
  }
  return tidy([
    ...head('en'), `🚗 Guest ${arrival ? 'pick-up' : 'drop'} – ${when}`, '',
    `👥 Guest: ${trip.guest_name}${trip.guest_count > 1 ? ` (${trip.guest_count} guests)` : ''}`,
    trip.guest_phone ? `📞 Guest contact: ${trip.guest_phone}` : null, travel,
    trip.ticket_no ? `🎫 Ticket: ${trip.ticket_no}` : null,
    `📍 ${arrival ? 'Pick up at' : 'Drop at'}: ${place || 'to be confirmed'}`, `🚗 Car: ${car}`,
    who ? `👤 Driver: ${who}` : null, '',
    arrival ? 'Please reach the pick-up point 30 minutes before arrival and keep the guest name board ready.' : 'Please confirm the pick-up time with the guest and reach the stay early.',
    trip.remarks ? `Note: ${trip.remarks}` : null, '', ...foot('en'),
  ])
}

export function whatsappLink(phone: string | undefined, text: string): string {
  // A leading 0 (09876…) or 00 (0091…) is a dialling prefix, not part of the number.
  let digits = String(phone ?? '').split(/[/,\n]/)[0].replace(/\D/g, '').replace(/^0+/, '')
  if (digits.length === 10) digits = '91' + digits
  return `https://wa.me/${digits.length >= 11 ? digits : ''}?text=${encodeURIComponent(text)}`
}
