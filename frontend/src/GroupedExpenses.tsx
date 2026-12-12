import { Fragment, ReactNode } from 'react'
import { sum } from './advances'
import { Row, rupees, showDate } from './api'

const number = (n: number, digits = 2) => n.toLocaleString('en-IN', { maximumFractionDigits: digits })

/**
 * Expense lines grouped by header, each group with its total, then a grand total and the total of each header.
 * headers: the Expense Header Master, for the units. hasBill: given on a PO, adds the Bill column.
 */
export default function GroupedExpenses({ lines, headers, hasBill, actions, menu }:
  { lines: Row[]; headers: Row[]; hasBill?: (line: Row) => boolean; actions?: (line: Row) => ReactNode
    /** the sort and filter menu of a column, drawn in its heading: given the field name and label */
    menu?: (field: string, label: string) => ReactNode }) {
  const sorted = [...lines].sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id)
  // Per header: a rate per unit (L, kg, Nos) from the lines that have a quantity; with none, the average per entry.
  const groups = [...new Set(lines.map((x) => x.category as string))].sort().map((header) => {
    const own = sorted.filter((x) => x.category === header)
    const unit = headers.find((h) => h.name === header)?.unit as string
    const measured = unit ? own.filter((x) => x.qty > 0) : []
    const qty = measured.reduce((total, x) => total + x.qty, 0)
    const missing = unit ? own.length - measured.length : 0
    return {
      header, own, amount: sum(own),
      qty: qty ? `${number(qty, 3)} ${unit}` : '',
      rate: unit && qty ? `₹${number(sum(measured) / qty)} per ${unit}` : `₹${number(sum(own) / own.length)} average`,
      note: missing ? `${missing} without quantity` : '',
    }
  })
  const before = 5 // columns left of Amount
  const after = (hasBill ? 1 : 0) + (actions ? 1 : 0) // columns right of Amount

  return (
    <>
      <h2>Expenses {menu && <span className="headcell">{menu('category', 'Header')}</span>}</h2>
      <div className="table-wrap">
        <table className="grouped">
          <thead>
            <tr>
              <th><span className="headcell">Date{menu?.('date', 'Date')}</span></th>
              <th><span className="headcell">Bill date{menu?.('bill_date', 'Bill date')}</span></th>
              <th><span className="headcell">Vehicle{menu?.('vehicle_no', 'Vehicle')}</span></th>
              <th><span className="headcell">Paid to{menu?.('paid_to', 'Paid to')}</span></th>
              <th className="num"><span className="headcell">Qty{menu?.('qty', 'Qty')}</span></th>
              <th className="num"><span className="headcell">Amount ₹{menu?.('amount', 'Amount')}</span></th>
              {hasBill && <th>Bill</th>}{actions && <th className="screen-only">Action</th>}
            </tr>
          </thead>
          {groups.map((g) => (
            <Fragment key={g.header}>
              <tbody>
                <tr className="group-head"><td colSpan={before + 1 + after}>{g.header}</td></tr>
                {g.own.map((x) => (
                  <tr key={x.id}>
                    <td data-label="Date" className="date">{showDate(x.date)}</td>
                    <td data-label="Bill date" className="date">{showDate(x.bill_date)}</td>
                    <td data-label="Vehicle">{x.vehicle_no}</td>
                    <td data-label="Paid to">{x.paid_to}</td>
                    <td data-label="Qty" className="num">{x.qty?.toLocaleString('en-IN')}</td>
                    <td data-label="Amount" className="num">{x.amount.toLocaleString('en-IN')}</td>
                    {hasBill && <td data-label="Bill">{hasBill(x) ? 'Yes' : 'No'}</td>}
                    {actions && <td className="row-actions screen-only">{actions(x)}</td>}
                  </tr>
                ))}
                <tr className="group-total">
                  <td colSpan={before}>{g.header} total</td>
                  <td className="num">{number(g.amount)}</td>
                  {after > 0 && <td colSpan={after} />}
                </tr>
                {/* the line of the "Total by header" table below, for this header only */}
                <tr className="group-summary">
                  <td colSpan={before + 1 + after}>
                    <span>Count <b>{g.own.length}</b></span>
                    {g.qty && <span>Quantity <b>{g.qty}</b></span>}
                    <span>Amount <b>{rupees(g.amount)}</b></span>
                    {(g.rate || g.note) && <span>{g.rate && <>Average / rate <b>{g.rate}</b></>}{g.note && <small> ({g.note})</small>}</span>}
                  </td>
                </tr>
              </tbody>
            </Fragment>
          ))}
          {/* not a tfoot: a browser prints that again at the foot of every page */}
          <tbody>
            <tr className="grand-total">
              <td colSpan={before}>Grand total</td>
              <td className="num">{number(sum(lines))}</td>
              {after > 0 && <td colSpan={after} />}
            </tr>
          </tbody>
        </table>
      </div>
      <h2>Total by header</h2>
      <table className="by-category">
        <thead>
          <tr><th>Header</th><th className="num">Count</th><th className="num">Quantity</th><th className="num">Amount</th><th className="num">Average / rate</th></tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.header}>
              <td data-label="Header">{g.header}</td>
              <td data-label="Count" className="num">{g.own.length}</td>
              <td data-label="Quantity" className="num">{g.qty}</td>
              <td data-label="Amount" className="num">{rupees(g.amount)}</td>
              <td data-label="Average / rate" className="num">{g.rate}{g.note && <small className="muted"> ({g.note})</small>}</td>
            </tr>
          ))}
        </tbody>
        <tfoot><tr><td>Total</td><td className="num">{lines.length}</td><td /><td className="num">{rupees(sum(lines))}</td><td /></tr></tfoot>
      </table>
    </>
  )
}
