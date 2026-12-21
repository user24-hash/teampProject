/** One entry per list screen. The table and the form are both built from this. */
import { todayIso } from './api'

export type FieldType = 'text' | 'number' | 'date' | 'time' | 'select' | 'bool' | 'vehicle' | 'vehicleno' | 'driver' | 'category' | 'department'

export interface Field {
  name: string
  label: string
  type?: FieldType
  options?: string[]
  required?: boolean
  default?: unknown
  /** false: form only, not a table column */
  list?: boolean
  /** show a dropdown filter above the table */
  filter?: boolean
  /** add up in the total row */
  total?: boolean
  /** suggest values already used, to avoid new spellings */
  suggest?: boolean
  /** a line of help under the box on the form */
  hint?: string
  /** a shorter column heading, where the table is tight */
  short?: string
}

export interface Screen {
  title: string
  endpoint: string
  singular: string
  fields: Field[]
  fixed?: Record<string, string>
  dateFilter?: boolean
  /** [name field, phone field] pairs: one fills in the other from what was typed before */
  contacts?: [string, string][]
}

const trips = (direction: 'Arrival' | 'Departure'): Screen => ({
  title: `Guest ${direction}s`,
  singular: direction.toLowerCase(),
  endpoint: 'trips',
  contacts: [['guest_name', 'guest_phone']],
  fixed: { direction },
  dateFilter: true,
  fields: [
    { name: 'date', label: `${direction} date`, type: 'date', get default() { return todayIso() } },
    { name: 'time', label: 'Time', type: 'time' },
    { name: 'mode', label: 'Mode', type: 'select', options: ['', 'Train', 'Flight', 'Bus', 'Road'], filter: true },
    { name: 'guest_name', label: 'Guest name', required: true },
    { name: 'guest_count', label: 'Guests', type: 'number', default: 1, total: true },
    { name: 'guest_phone', label: 'Guest phone', list: false },
    { name: 'ticket_no', label: 'Train / flight no. or PNR', list: false },
    { name: 'from_place', label: direction === 'Arrival' ? 'Coming from' : 'Departure from', suggest: true },
    { name: 'to_place', label: direction === 'Arrival' ? 'Arrival point' : 'Going to', suggest: true },
    { name: 'needs_car', label: 'Car needed', type: 'bool', default: true, list: false },
    { name: 'vehicle_id', label: 'Car', type: 'vehicle' },
    { name: 'driver_id', label: 'Driver', type: 'driver' },
    { name: 'status', label: 'Status', type: 'select', options: ['Pending', 'Done', 'Cancelled'], default: 'Pending', filter: true },
    { name: 'remarks', label: 'Remarks' },
  ],
})

export const SCREENS = {
  arrivals: trips('Arrival'),
  departures: trips('Departure'),
  register: {
    title: 'Vehicle Register',
    singular: 'register entry',
    endpoint: 'vehicle-register',
    dateFilter: true,
    fields: [
      // get: the day the form is opened, not the day the page was loaded
      { name: 'date', label: 'Date', type: 'date', required: true, get default() { return todayIso() } },
      { name: 'person_name', label: 'Name', required: true, suggest: true },
      { name: 'wheels', label: 'Type', type: 'select', options: ['', '4W', '2W'], filter: true },
      { name: 'vehicle_id', label: 'Vehicle', type: 'vehicle', required: true },
      { name: 'driver_id', label: 'Driver', type: 'driver' }, // asked only for a 4W
      { name: 'from_place', label: 'From', suggest: true },
      { name: 'to_place', label: 'To', suggest: true },
      { name: 'approx_km', label: 'Approx km', type: 'number', total: true },
      { name: 'time_out', label: 'Taken time', type: 'time' },
      { name: 'time_in', label: 'Return time', type: 'time' },
      { name: 'vehicle_status', label: 'Vehicle status', suggest: true },
      { name: 'remarks', label: 'Remarks' },
    ],
  } satisfies Screen,
  demos: {
    title: 'Demo Sessions',
    singular: 'demo session',
    endpoint: 'demo-sessions',
    contacts: [['team_person', 'team_phone']],
    dateFilter: true,
    fields: [
      { name: 'date', label: 'Date', type: 'date', required: true, get default() { return todayIso() } },
      { name: 'start_time', label: 'Start time', type: 'time', required: true },
      { name: 'event_type', label: 'Event type', default: 'Demo', suggest: true },
      { name: 'location', label: 'Event / Location', required: true, suggest: true },
      { name: 'sampark_sutra', label: 'Sampark sutra', suggest: true },
      { name: 'lead_by', label: 'Lead by', suggest: true },
      { name: 'team_person', label: 'Team lead person', suggest: true },
      { name: 'team_phone', label: 'Team lead mobile', suggest: true, list: false },
      { name: 'pickup_place', label: 'Pickup place', suggest: true },
      { name: 'pickup_time', label: 'Pickup time', type: 'time' },
      { name: 'vehicle_id', label: 'Vehicle', type: 'vehicle' },
      { name: 'driver_id', label: 'Driver', type: 'driver' },
      { name: 'status', label: 'Status', type: 'select', options: ['Pending', 'Done', 'Cancelled'], default: 'Pending', filter: true },
      { name: 'remarks', label: 'Remarks', list: false },
    ],
  } satisfies Screen,
  expenses: {
    title: 'Expenses',
    singular: 'expense',
    endpoint: 'expenses',
    contacts: [['paid_to', 'phone']],
    dateFilter: true,
    fields: [
      { name: 'date', label: 'Date', type: 'date', required: true, get default() { return todayIso() } },
      { name: 'bill_date', label: 'Bill date', type: 'date', hint: 'The day the bill was paid. Left empty unless you fill it in.' },
      { name: 'category', label: 'Header', type: 'category', default: 'Diesel', filter: true },
      { name: 'department', label: 'Department', short: 'Dept.', type: 'department', filter: true,
        hint: 'Optional. Pick from the Department Master.' },
      { name: 'wheels', label: 'Type', type: 'select', options: ['', '2W', '4W'], filter: true },
      { name: 'vehicle_no', label: 'Vehicle no.', type: 'vehicleno' },
      { name: 'qty', label: 'Quantity', type: 'number', total: true },
      { name: 'amount', label: 'Amount ₹', type: 'number', required: true, total: true },
      { name: 'paid_to', label: 'Paid to', suggest: true },
      { name: 'phone', label: 'Contact no.' },
      { name: 'remarks', label: 'Remarks' },
    ],
  } as Screen,
  /** The advances box on the Expenses screen. */
  advance: {
    title: 'Advances',
    singular: 'advance',
    endpoint: 'money-entries',
    fixed: { kind: 'Advance' },
    fields: [
      { name: 'date', label: 'Date', type: 'date', required: true, get default() { return todayIso() } },
      { name: 'amount', label: 'Amount ₹', type: 'number', required: true },
      { name: 'note', label: 'Note' },
    ],
  } as Screen,
  /** The POs tab of Money. A PO made from expenses is created there; a typed one has no expense lines. */
  pos: {
    title: 'POs',
    singular: 'PO without lines',
    endpoint: 'money-entries',
    fixed: { kind: 'PO' },
    dateFilter: true,
    fields: [
      { name: 'date', label: 'Date', type: 'date', required: true, get default() { return todayIso() } },
      { name: 'amount', label: 'Amount ₹', type: 'number', required: true, total: true },
      { name: 'po_no', label: 'PO no.' }, // left empty, the server numbers it
      { name: 'note', label: 'Note' },
    ],
  } as Screen,
  vehicles: {
    title: 'Vehicles',
    singular: 'vehicle',
    endpoint: 'vehicles',
    fields: [
      { name: 'wheels', label: 'Type', type: 'select', options: ['4W', '2W'], default: '4W', filter: true },
      { name: 'vehicle_no', label: 'Vehicle no.', required: true },
      { name: 'model', label: 'Model', suggest: true },
      { name: 'from_whom', label: 'From whom', suggest: true },
      { name: 'driver_id', label: 'Driver', type: 'driver' },
      { name: 'remarks', label: 'Remarks' },
    ],
  } as Screen,
  drivers: {
    title: 'Drivers Master',
    singular: 'driver',
    endpoint: 'drivers',
    contacts: [['name', 'phone']],
    fields: [
      { name: 'name', label: 'Name', required: true },
      { name: 'phone', label: 'Contact no.' },
      { name: 'kind', label: 'Kind', type: 'select', options: ['Regular', 'New'], default: 'Regular', filter: true },
      { name: 'joined_on', label: 'Joined', type: 'date', get default() { return todayIso() } },
      { name: 'salary', label: 'Salary ₹', type: 'number' },
      { name: 'pay_basis', label: 'Per', type: 'select', options: ['Month', 'Day'], default: 'Month' },
      { name: 'salary_from', label: 'Count salary from', type: 'date' },
      { name: 'active', label: 'Active', type: 'bool', default: true },
      { name: 'remarks', label: 'Remarks' },
    ],
  } as Screen,
  plan: {
    title: 'Action Plan',
    singular: 'department',
    endpoint: 'action-plan',
    contacts: [['responsible_person', 'phone']],
    fields: [
      { name: 'department', label: 'Department', type: 'department', required: true },
      { name: 'responsible_person', label: 'Responsible person' },
      { name: 'phone', label: 'Contact no.' },
      { name: 'strength', label: 'Strength', type: 'number', default: 0, total: true },
      { name: 'from_date', label: 'Pick-up from', type: 'date', get default() { return todayIso() } },
      { name: 'to_date', label: 'Till', type: 'date' },
      { name: 'from_location', label: 'Location', suggest: true },
      { name: 'pick_time', label: 'Pick time', type: 'time' },
      { name: 'two_wh', label: '2W', type: 'number', default: 0, total: true },
      { name: 'four_wh', label: '4W', type: 'number', default: 0, total: true },
      { name: 'bus', label: 'Bus', type: 'number', default: 0, total: true },
      { name: 'remarks', label: 'Remarks' },
    ],
  } as Screen,
  hires: {
    title: 'Hired Vehicles',
    singular: 'hired vehicle',
    endpoint: 'hires',
    fields: [
      { name: 'vehicle_id', label: 'Vehicle', type: 'vehicle', required: true },
      { name: 'rented_from', label: 'Rented from', suggest: true },
      { name: 'rent_per_day', label: 'Rent per day ₹', type: 'number', required: true },
      { name: 'start_date', label: 'Hired from', type: 'date', required: true, get default() { return todayIso() } },
      { name: 'end_date', label: 'Returned on', type: 'date' },
      { name: 'remarks', label: 'Remarks' },
    ],
  } as Screen,
  categories: {
    title: 'Expense Header Master',
    singular: 'header',
    endpoint: 'expense-categories',
    fields: [
      { name: 'name', label: 'Name', required: true },
      { name: 'unit', label: 'Quantity unit', type: 'select', options: ['', 'L', 'kg', 'Nos'] },
      { name: 'active', label: 'Active', type: 'bool', default: true },
    ],
  } as Screen,
  departments: {
    title: 'Department Master',
    singular: 'department',
    endpoint: 'departments',
    fields: [
      { name: 'name', label: 'Name', required: true },
      { name: 'active', label: 'Active', type: 'bool', default: true },
    ],
  } as Screen,
  locations: {
    title: 'Stay locations',
    singular: 'location',
    endpoint: 'stay-locations',
    fields: [
      { name: 'name', label: 'Location', required: true },
      { name: 'capacity', label: 'Capacity', type: 'number', default: 0, total: true },
    ],
  } as Screen,
}
