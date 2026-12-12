import { useState } from 'react'
import { api, Row, rupees, showDate } from './api'
import Modal from './Modal'

/** Phone photos are several MB. Longest side 1600 px keeps a bill readable at about 300 KB. */
async function shrink(file: File): Promise<Blob> {
  const image = await createImageBitmap(file).catch(() => {
    throw new Error('This file is not a photo that can be read. Use a JPG or PNG photo.')
  })
  const scale = Math.min(1, 1600 / Math.max(image.width, image.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(image.width * scale)
  canvas.height = Math.round(image.height * scale)
  const draw = canvas.getContext('2d')!
  draw.fillStyle = '#fff' // JPG has no see-through parts
  draw.fillRect(0, 0, canvas.width, canvas.height)
  draw.drawImage(image, 0, 0, canvas.width, canvas.height)
  return new Promise((done) => canvas.toBlob((blob) => done(blob!), 'image/jpeg', 0.8))
}

export default function BillsDialog({ expense, bills, onChanged, onClose }:
  { expense: Row; bills: Row[]; onChanged: () => unknown; onClose: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (err) {
      setError((err as Error).message)
    }
    await onChanged()
    setBusy(false)
  }

  const add = (files: File[]) => run(async () => {
    for (const file of files) {
      const photo = await shrink(file)
      const response = await fetch(`/api/bills/${expense.id}`, { method: 'POST', headers: { 'Content-Type': 'image/jpeg' }, body: photo })
        .catch(() => { throw new Error('Cannot reach the server. Is the app still running on the main computer?') })
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || `Request failed (${response.status})`)
    }
  })

  const remove = (id: number) => {
    if (window.confirm('Remove this bill photo? It cannot be brought back.')) run(() => api(`bills/${id}`, 'DELETE'))
  }

  return (
    <Modal title="Bills" onClose={onClose}>
      <p>{showDate(expense.date)} · {expense.category} · <b>{rupees(expense.amount)}</b> {expense.paid_to}</p>
      <label>Add bill photo{' '}
        <input type="file" accept="image/*" multiple disabled={busy}
          onChange={(e) => { add([...e.target.files!]); e.target.value = '' }} />
      </label>
      {busy && <p className="muted">Saving…</p>}
      {error && <p className="error">{error}</p>}
      {!bills.length && <p className="muted">No bill photo yet.</p>}
      <div className="bill-photos">
        {bills.map((b, i) => (
          <figure key={b.id}>
            <a href={`/api/bills/${b.id}/image`} target="_blank" rel="noreferrer">
              <img src={`/api/bills/${b.id}/image`} alt={`Bill photo ${i + 1}`} />
            </a>
            <button className="danger" disabled={busy} onClick={() => remove(b.id)}>Remove</button>
          </figure>
        ))}
      </div>
    </Modal>
  )
}
