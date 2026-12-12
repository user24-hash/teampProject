import { useEffect, useState } from 'react'
import { api, Row } from './api'
import Modal from './Modal'
import { when } from './pages/History'

/** Every change made to one entry, newest first. */
export default function EntryHistory({ resource, id, onClose }: { resource: string; id: number; onClose: () => void }) {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api<Row[]>(`history?resource=${resource}&record_id=${id}`).then(setRows).catch((e) => setError(e.message))
  }, [resource, id])
  return (
    <Modal title="History of this entry" onClose={onClose}>
      {error && <p className="error">{error}</p>}
      {rows && !rows.length && <p className="muted">Not changed since it was imported.</p>}
      <ul className="entry-history">
        {rows?.map((r) => (
          <li key={r.id}>
            <b>{r.action}</b> · {when(r.at)} · computer {r.computer}
            <div>{r.changes}</div>
          </li>
        ))}
      </ul>
    </Modal>
  )
}
