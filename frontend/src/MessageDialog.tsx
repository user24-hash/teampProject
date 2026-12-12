import { useEffect, useState } from 'react'
import { api, copyText, Row } from './api'
import { Contact, phoneOf } from './contacts'
import { demoMessage } from './demos'
import { MESSAGE } from './messageConfig'
import { driverMessage, guestMessage, Lang, whatsappLink } from './messages'
import Modal from './Modal'

function savedLang(): Lang {
  try {
    return localStorage.getItem('sth-msg-lang') === 'en' ? 'en' : 'hi'
  } catch {
    return 'hi'
  }
}

export function LanguageSwitch({ lang, onChange }: { lang: Lang; onChange: (l: Lang) => void }) {
  return (
    <span className="switch">
      <button type="button" className={lang === 'hi' ? 'primary' : ''} onClick={() => onChange('hi')}>हिंदी</button>
      <button type="button" className={lang === 'en' ? 'primary' : ''} onClick={() => onChange('en')}>English</button>
    </span>
  )
}

export function MessageBox({ title, initial, phone }: { title: string; initial: string; phone?: string }) {
  const [text, setText] = useState(initial)
  const [done, setDone] = useState('')
  return (
    <div className="message">
      <h3>{title}</h3>
      <textarea value={text} onChange={(e) => { setText(e.target.value); setDone('') }} rows={16} />
      <div className="actions left">
        <button type="button" className="primary"
          onClick={async () => setDone((await copyText(text)) ? 'Copied' : 'Could not copy. Select the text and press Ctrl+C.')}>
          Copy
        </button>
        <a className="button" href={whatsappLink(phone, text)} target="_blank" rel="noopener noreferrer">Open in WhatsApp</a>
        <span className="muted">{done}</span>
      </div>
      <small className="muted">{phone ? `Number: ${phone}` : 'No phone number saved. WhatsApp will ask you to choose the contact.'}</small>
    </div>
  )
}

export default function MessageDialog({ trip, vehicle, driver, onClose }:
  { trip: Row; vehicle?: Row; driver?: Row; onClose: () => void }) {
  const [lang, setLang] = useState<Lang>(savedLang)
  const choose = (l: Lang) => {
    setLang(l)
    try { localStorage.setItem('sth-msg-lang', l) } catch { /* not important */ }
  }
  const missing = [!trip.date && 'date', !trip.time && 'time', !vehicle && 'car', !driver && 'driver',
    driver && !driver.phone && 'driver phone'].filter(Boolean)
  return (
    <Modal title={`Messages – ${trip.guest_name}`} onClose={onClose}>
      <p>Language <LanguageSwitch lang={lang} onChange={choose} /></p>
      {missing.length > 0 && <p className="notice">Not filled in yet: {missing.join(', ')}.</p>}
      <div className="two">
        {/* key: switching language starts the boxes again from the new wording */}
        <MessageBox key={'g' + lang} title="To guest" initial={guestMessage(trip, vehicle, driver, lang)} phone={trip.guest_phone} />
        <MessageBox key={'d' + lang} title="To driver" initial={driverMessage(trip, vehicle, lang)} phone={driver?.phone} />
      </div>
      <p className="muted">You can edit the text before copying. The app does not send anything by itself.</p>
    </Modal>
  )
}

/** The demo message for the driver, and the same text for the team person, the lead and the fixed people in messageConfig. */
export function DemoMessages({ demo, vehicles, drivers }: { demo: Row; vehicles: Row[]; drivers: Row[] }) {
  const driver = drivers.find((d) => d.id === demo.driver_id)
  const text = demoMessage(demo, vehicles, drivers)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [group, setGroup] = useState(text)
  const [done, setDone] = useState('')
  useEffect(() => {
    api<Contact[]>('contacts').then(setContacts).catch(() => { /* the lead then has no number */ })
  }, [])
  const people = [
    demo.team_person && { name: `${demo.team_person} (team)`, phone: demo.team_phone as string },
    demo.lead_by && { name: `${demo.lead_by} (lead)`, phone: phoneOf(contacts, demo.lead_by) },
    ...MESSAGE.demoGroup.map((p) => ({ name: p.name, phone: p.phone })),
  ].filter(Boolean) as { name: string; phone: string }[]
  return (
    <>
      <MessageBox title={`To driver – ${driver?.name ?? ''}`} initial={text} phone={driver?.phone} />
      <div className="message">
        <h3>Group message – team, lead and others</h3>
        <textarea value={group} onChange={(e) => { setGroup(e.target.value); setDone('') }} rows={12} aria-label="Group message" />
        <div className="actions left">
          <button type="button" className="primary"
            onClick={async () => setDone((await copyText(group)) ? 'Copied' : 'Could not copy. Select the text and press Ctrl+C.')}>
            Copy
          </button>
          <span className="muted">{done}</span>
        </div>
        <div className="actions left">
          {people.map((p) => p.phone
            ? <a key={p.name} className="button" href={whatsappLink(p.phone, group)} target="_blank" rel="noopener noreferrer">WhatsApp {p.name}</a>
            : <button key={p.name} type="button" disabled title="No mobile number saved">WhatsApp {p.name}</button>)}
        </div>
        {people.some((p) => !p.phone) && <small className="muted">A greyed button has no mobile number yet. The lead's number comes from earlier records; Sampal Sutar's is set in messageConfig.ts.</small>}
      </div>
    </>
  )
}
