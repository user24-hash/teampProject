import { Row, rupees } from './api'
import { Field } from './screens'

/** The choices of one filter: each value in use, once, in order. */
const choices = (rows: Row[], name: string) =>
  [...new Set(rows.map((r) => r[name]).filter((v) => v !== null && v !== undefined && v !== '').map(String))]
    .sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))

/** One dropdown per field, offering the values found in the rows. Dates have their own From and To boxes. */
export default function FieldFilters({ fields, rows, values, onChange }:
  { fields: Field[]; rows: Row[]; values: Record<string, string>; onChange: (values: Record<string, string>) => void }) {
  return (
    <>
      {fields.filter((f) => f.type !== 'date').map((f) => {
        const picked = values[f.name] ?? ''
        const list = choices(rows, f.name)
        if (picked && !list.includes(picked)) list.push(picked) // still shown after its last line is gone
        return (
          <label key={f.name}>{f.label}
            <select aria-label={f.label} value={picked} onChange={(e) => onChange({ ...values, [f.name]: e.target.value })}>
              <option value="">All</option>
              {list.map((v) => (
                <option key={v} value={v}>{f.name === 'amount' ? rupees(Number(v)) : f.type === 'number' ? Number(v).toLocaleString('en-IN') : v}</option>
              ))}
            </select>
          </label>
        )
      })}
    </>
  )
}
