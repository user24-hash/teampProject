import { FormEvent, useCallback, useEffect, useState } from 'react'
import { api, Row, rupees, showDate, todayIso } from './api'
import DateBox from './DateBox'
import Modal from './Modal'

type Kind = 'salary' | 'rent'

/** What is left to pay each driver or hired vehicle, and what has been paid. */
export default function PayPanel({ kind, version }: { kind: Kind; version: unknown }) {
  const [data, setData] = useState<{ rows: Row[]; payments: Row[] }>({ rows: [], payments: [] })
  const [paying, setPaying] = useState<Row | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    api('pay').then((all) => {
      setData({ rows: all[kind], payments: all.payments.filter((p: Row) => p.kind === kind) })
      setError('')
    }).catch((err) => setError(err.message))
  }, [kind])
  useEffect(load, [load, version])

  const salary = kind === 'salary'
  const who = salary ? 'Driver' : 'Vehicle'
  const days = salary ? 'Days worked' : 'Days present'
  // Largest dues first. A driver with no salary or start date is listed apart, to be set up.
  const ready = data.rows.filter((r) => !r.problem).sort((a, b) => b.to_pay - a.to_pay)
  const notReady = data.rows.filter((r) => r.problem)
  const due = ready.filter((r) => r.to_pay > 0)

  return (
    <div className="pay">
      <h2>{salary ? 'Salary' : 'Rent'} to pay (up to today)</h2>
      {error && <p className="error">{error}</p>}
      {salary && <p className="muted">Only drivers of kind <b>New</b>. Regular drivers are paid by the company.</p>}
      <p>To pay now: <b>{rupees(Math.round(due.reduce((s, r) => s + r.to_pay, 0) * 100) / 100)}</b> · {who.toLowerCase()}s with dues: <b>{due.length}</b></p>
      <div className="table-wrap">
        <table className="log">
          <thead>
            <tr><th>{who}</th><th className="num">Per day</th><th>Paid up to</th><th className="num">{days}</th>
              <th className="num">Earned</th><th className="num">Carried over</th><th className="num">To pay</th><th></th></tr>
          </thead>
          <tbody>
            {ready.map((r) => (
              <tr key={r.id}>
                <td data-label={who}>
                  {r.name}{r.rented_from && <span className="muted"> · {r.rented_from}</span>}
                  {r.unmarked > 0 && <div className="bad">{r.unmarked} day(s) not marked</div>}
                </td>
                <td data-label="Per day" className="num">{r.rate ? rupees(r.rate) : ''}</td>
                <td data-label="Paid up to">{r.paid_up_to ? showDate(r.paid_up_to) : <span className="muted">Never</span>}</td>
                <td data-label={days} className="num">{r.days}</td>
                <td data-label="Earned" className="num">{rupees(r.earned)}</td>
                <td data-label="Carried over" className="num">{rupees(r.carried)}</td>
                <td data-label="To pay" className="num"><b className={r.to_pay < 0 ? 'bad' : ''}>{rupees(r.to_pay)}</b></td>
                <td className="row-actions"><button onClick={() => setPaying(r)}>Pay</button></td>
              </tr>
            ))}
            {!ready.length && <tr><td colSpan={8} className="muted">{salary ? 'No New driver is set up for salary yet.' : 'No hired vehicle yet.'}</td></tr>}
          </tbody>
        </table>
      </div>
      {notReady.length > 0 && (
        <div className="notice">
          <b>Not set up for salary ({notReady.length})</b> · fix on the <a href="#/drivers">Drivers screen</a>
          <ul>{notReady.map((r) => <li key={r.id}>{r.name}: {r.problem}</li>)}</ul>
        </div>
      )}
      <p className="muted">A minus amount was paid early and is taken off next time. Each payment is also an expense; delete that expense to undo it.</p>
      <h2>Payment record</h2>
      <div className="table-wrap">
        <table className="log">
          <thead>
            <tr><th>Paid on</th><th>{who}</th><th>From</th><th>To</th><th className="num">Days</th><th className="num">Per day</th>
              <th className="num">Paid</th></tr>
          </thead>
          <tbody>
            {data.payments.map((p) => (
              <tr key={p.id}>
                <td data-label="Paid on" className="date">{showDate(p.date)}</td>
                <td data-label={who}>{p.name}</td>
                <td data-label="From" className="date">{showDate(p.from_date)}</td>
                <td data-label="To" className="date">{showDate(p.to_date)}</td>
                <td data-label="Days" className="num">{p.days}</td>
                <td data-label="Per day" className="num">{rupees(p.rate)}</td>
                <td data-label="Paid" className="num">{rupees(p.amount)}</td>
              </tr>
            ))}
            {!data.payments.length && <tr><td colSpan={7} className="muted">Nothing paid yet.</td></tr>}
          </tbody>
        </table>
      </div>
      {paying && <PayDialog kind={kind} item={paying} onClose={() => { setPaying(null); load() }} />}
    </div>
  )
}

function PayDialog({ kind, item, onClose }: { kind: Kind; item: Row; onClose: () => void }) {
  const [upTo, setUpTo] = useState(todayIso)
  const [account, setAccount] = useState<Row | null>(null)
  const [amount, setAmount] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  // The amount follows the chosen date.
  useEffect(() => {
    setAccount(null)
    if (!upTo) return
    let stale = false
    api(`pay?up_to=${upTo}`).then((all) => {
      if (stale) return
      const found = all[kind].find((r: Row) => r.id === item.id)
      setAccount(found)
      setAmount(found.to_pay > 0 ? String(found.to_pay) : '')
    }).catch((err) => setError(err.message))
    return () => { stale = true }
  }, [kind, item.id, upTo])

  async function save(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await api(`pay/${kind}/${item.id}`, 'POST', {
        up_to: upTo, amount: Number(amount), seen: account!.to_pay,
      })
      onClose()
    } catch (err) {
      setError((err as Error).message)
      setSaving(false)
    }
  }

  return (
    <Modal title={`Pay ${item.name}`} onClose={onClose}>
      <form onSubmit={save}>
        <div className="form-grid">
          <label><span>Up to date *</span><DateBox value={upTo} required onChange={setUpTo} /></label>
          <label><span>Amount ₹ *</span>
            <input type="number" step="any" min="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} />
          </label>
        </div>
        {account && (
          <p>
            {account.from_date ? `${showDate(account.from_date)} to ${showDate(upTo)}: ${account.days} day(s), ${rupees(account.earned)}` : 'No new days.'}
            {account.carried !== 0 && ` · carried over ${rupees(account.carried)}`} · <b>To pay {rupees(account.to_pay)}</b>
          </p>
        )}
        {account && account.unmarked > 0 && <p className="notice">{account.unmarked} day(s) are not marked. Once paid, they cannot be marked.</p>}
        {error && <p className="error">{error}</p>}
        <div className="actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={saving || !account}>{saving ? 'Saving…' : 'Pay and add expense'}</button>
        </div>
      </form>
    </Modal>
  )
}
