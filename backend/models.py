"""One table per sheet. The *Base classes validate input; the table classes store it."""
import datetime as dt
from typing import Optional

from pydantic import NaiveDatetime, field_validator, model_validator
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

CATEGORIES = [
    "Diesel", "Petrol", "CNG", "Repair & Maint", "Gen & Maint", "Puncture",
    "Car Washing", "Parking", "Travelling Tkt", "Driver Salary", "Vehicle Rent", "Other",
]  # the list a new database starts with; after that the Expense Header Master screen decides
FUEL = ["Diesel", "Petrol", "CNG"]
UNITS = {"Diesel": "L", "Petrol": "L", "CNG": "kg"}
PAY_CATEGORIES = ["Driver Salary", "Vehicle Rent"]
FIXED_CATEGORIES = FUEL + ["Repair & Maint"] + PAY_CATEGORIES  # reports and payments find these by name
MOST = 1_000_000  # the largest count of people, vehicles or places that makes sense


def norm_vehicle(value: str) -> str:
    return "".join(c for c in (value or "").upper() if c.isalnum())


def _one_of(value, allowed):
    if value not in allowed:
        raise ValueError(f"must be one of: {', '.join(a for a in allowed if a)}")
    return value


def _required(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError("is required")
    return value


class Input(SQLModel):
    # "Infinity" and "NaN" are not amounts.
    model_config = {"allow_inf_nan": False}


class DriverBase(Input):
    name: str
    phone: str = ""
    kind: str = "Regular"
    joined_on: Optional[dt.date] = None
    salary: Optional[float] = Field(default=None, ge=0)
    pay_basis: str = "Month"
    salary_from: Optional[dt.date] = None  # days before this are not counted by the app
    remarks: str = ""
    active: bool = True

    _name = field_validator("name")(_required)
    _kind = field_validator("kind")(lambda v: _one_of(v, ["Regular", "New"]))
    _basis = field_validator("pay_basis")(lambda v: _one_of(v, ["Month", "Day"]))


class Driver(DriverBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class VehicleBase(Input):
    wheels: str = "4W"
    vehicle_no: str = Field(unique=True)
    model: str = ""
    from_whom: str = ""
    driver_id: Optional[int] = Field(default=None, foreign_key="driver.id")
    remarks: str = ""
    department: str = ""  # no longer on screen: each trip has its own department; kept to fill old trips once
    rider_name: str = ""  # a 2W has a typed name (anyone); a 4W has a driver from the Drivers Master
    rider_phone: str = ""  # the 2W name's contact no.
    # Fuel tracking starts on fuel_start_date, with about start_fuel litres in the tank. Blank: not tracked.
    tank_litres: Optional[float] = Field(default=None, gt=0, le=MOST)
    start_fuel: Optional[float] = Field(default=None, ge=0, le=MOST)
    fuel_start_date: Optional[dt.date] = None
    expected_kmpl: Optional[float] = Field(default=None, gt=0, le=1000)  # what it should give, set by the user
    no_fuel_tracking: bool = False  # hired or personal: its trips need km only

    _wheels = field_validator("wheels")(lambda v: _one_of(v, ["2W", "4W"]))
    _no = field_validator("vehicle_no")(lambda v: _required(norm_vehicle(v)))
    _dept = field_validator("department")(lambda v: " ".join((v or "").split()))
    _rider = field_validator("rider_name", "rider_phone")(lambda v: " ".join((v or "").split()))

    @model_validator(mode="after")
    def _one_kind_of_driver(self):
        if self.wheels == "2W":
            self.driver_id = None
        else:
            self.rider_name = self.rider_phone = ""
        return self


class Vehicle(VehicleBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class GuestTripBase(Input):
    direction: str
    date: Optional[dt.date] = None
    time: Optional[dt.time] = None
    mode: str = ""
    guest_name: str
    guest_count: int = Field(default=1, ge=0, le=MOST)
    guest_phone: str = ""
    ticket_no: str = ""
    from_place: str = ""
    to_place: str = ""
    needs_car: bool = True
    vehicle_id: Optional[int] = Field(default=None, foreign_key="vehicle.id")
    driver_id: Optional[int] = Field(default=None, foreign_key="driver.id")
    status: str = "Pending"
    remarks: str = ""

    _name = field_validator("guest_name")(_required)
    _dir = field_validator("direction")(lambda v: _one_of(v, ["Arrival", "Departure"]))
    _status = field_validator("status")(lambda v: _one_of(v, ["Pending", "Done", "Cancelled"]))


class GuestTrip(GuestTripBase, table=True):
    __tablename__ = "guest_trip"
    id: Optional[int] = Field(default=None, primary_key=True)


class MoneyEntryBase(Input):
    date: dt.date
    kind: str
    amount: float = Field(gt=0)
    po_no: str = ""
    note: str = ""

    _kind = field_validator("kind")(lambda v: _one_of(v, ["Advance", "PO"]))


class MoneyEntry(MoneyEntryBase, table=True):
    __tablename__ = "money_entry"
    id: Optional[int] = Field(default=None, primary_key=True)


def advance_label(date, amount, note="") -> str:
    return f"Advance {date:%d-%m-%Y} ₹{amount:,.0f}" + (f" {note}" if note else "")


class ExpenseBase(Input):
    date: dt.date
    category: str
    department: str = ""  # optional; the list offers the Action plan departments
    wheels: str = ""
    vehicle_no: str = ""
    qty: Optional[float] = Field(default=None, ge=0)
    amount: float = Field(ge=0)
    paid_to: str = ""
    phone: str = ""
    remarks: str = ""
    # The day the bill was paid; the entry is often made a few days later. Optional, never filled in by itself.
    bill_date: Optional[dt.date] = None
    # How it was paid, chosen by hand: from one advance, or still to be collected from Store, or not set.
    advance_id: Optional[int] = Field(default=None, foreign_key="money_entry.id")
    from_store: bool = False
    full_tank: bool = False  # fuel only: the tank was filled to full (used for the average)
    trip_id: Optional[int] = Field(default=None, foreign_key="vehicle_register.id")  # the trip it was paid on

    @model_validator(mode="after")
    def _fuel_litres(self):
        if self.category in FUEL and not self.qty:
            raise ValueError("enter the litres from the fuel bill")
        return self

    @model_validator(mode="after")
    def _one_source(self):
        if self.advance_id and self.from_store:
            raise ValueError("choose an advance or Store, not both")
        return self

    @field_validator("bill_date")
    @classmethod
    def _not_future(cls, v):
        if v is not None and v > dt.date.today():
            raise ValueError("the bill cannot be paid in the future")
        return v

    _cat = field_validator("category")(_required)  # that it exists is checked against the database
    _wheels = field_validator("wheels")(lambda v: _one_of(v, ["", "2W", "4W"]))
    _no = field_validator("vehicle_no")(lambda v: (v or "").strip().upper())
    _dept = field_validator("department")(lambda v: " ".join((v or "").split()))


class Expense(ExpenseBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    # Set only by "Make PO" and the import, never by the add/edit form.
    po_id: Optional[int] = Field(default=None, foreign_key="money_entry.id")


class VehicleUseBase(Input):
    """One line of the paper tracking sheet: a vehicle given to a person."""
    date: dt.date
    person_name: str
    vehicle_id: int = Field(foreign_key="vehicle.id")
    wheels: str = ""  # copied from the vehicle, so the list can be filtered by it
    driver_id: Optional[int] = Field(default=None, foreign_key="driver.id")  # only for a 4W
    from_place: str = ""
    to_place: str = ""
    approx_km: Optional[float] = Field(default=None, ge=0)  # "Km run": closing - opening when the meter is read
    time_out: Optional[dt.time] = None
    time_in: Optional[dt.time] = None
    vehicle_status: str = ""
    remarks: str = ""
    opening_km: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    closing_km: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    opening_fuel: Optional[float] = Field(default=None, ge=0, le=MOST)  # fuel in the tank when it goes out
    closing_fuel: Optional[float] = Field(default=None, ge=0, le=MOST)  # fuel left after the trip, read off the gauge
    department: str = ""  # the department this trip is for (Department Master); optional

    _name = field_validator("person_name")(_required)
    _dept = field_validator("department")(lambda v: " ".join((v or "").split()))

    @model_validator(mode="after")
    def _meter(self):
        if self.closing_fuel is not None and self.closing_km is None:
            raise ValueError("enter the closing km with the fuel left")
        if self.closing_km is not None and self.opening_km is None:
            raise ValueError("enter the opening km before the closing km")
        if self.opening_km is not None:
            if self.time_out is None:
                raise ValueError("enter the taken time with the km, so the trips of a day are in order")
            if self.closing_km is not None and self.closing_km < self.opening_km:
                raise ValueError("closing km cannot be less than opening km")
            self.approx_km = None if self.closing_km is None else round(self.closing_km - self.opening_km, 1)
        return self


class VehicleUse(VehicleUseBase, table=True):
    __tablename__ = "vehicle_register"
    id: Optional[int] = Field(default=None, primary_key=True)


class DemoSessionBase(Input):
    date: dt.date
    start_time: dt.time
    event_type: str = "Demo"
    location: str
    sampark_sutra: str = ""
    lead_by: str = ""
    team_person: str = ""
    team_phone: str = ""
    pickup_place: str = ""
    pickup_time: Optional[dt.time] = None
    vehicle_id: Optional[int] = Field(default=None, foreign_key="vehicle.id")
    driver_id: Optional[int] = Field(default=None, foreign_key="driver.id")
    status: str = "Pending"
    remarks: str = ""

    _place = field_validator("location")(_required)
    _status = field_validator("status")(lambda v: _one_of(v, ["Pending", "Done", "Cancelled"]))


class DemoSession(DemoSessionBase, table=True):
    __tablename__ = "demo_session"
    id: Optional[int] = Field(default=None, primary_key=True)


class ExpenseCategoryBase(Input):
    name: str = Field(unique=True)
    unit: str = ""  # "": no quantity is asked
    active: bool = True

    _name = field_validator("name")(_required)
    _unit = field_validator("unit")(lambda v: _one_of(v, ["", "L", "kg", "Nos"]))


class ExpenseCategory(ExpenseCategoryBase, table=True):
    __tablename__ = "expense_category"
    id: Optional[int] = Field(default=None, primary_key=True)


class DepartmentBase(Input):
    """Department Master: expenses and the Action plan pick their department from it."""
    name: str = Field(unique=True)
    active: bool = True

    _name = field_validator("name")(lambda v: " ".join(_required(v).split()))


class Department(DepartmentBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class HireBase(Input):
    """A vehicle taken on rent. Rent counts only the days marked used."""
    vehicle_id: int = Field(foreign_key="vehicle.id")
    rented_from: str = ""
    rent_per_day: float = Field(gt=0)
    start_date: dt.date
    end_date: Optional[dt.date] = None
    remarks: str = ""

    @model_validator(mode="after")
    def _in_order(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("returned on is before hired from")
        return self


class Hire(HireBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class HireDay(SQLModel, table=True):
    __tablename__ = "hire_day"
    __table_args__ = (UniqueConstraint("hire_id", "date"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    hire_id: int = Field(foreign_key="hire.id", index=True)
    date: dt.date


class Payment(SQLModel, table=True):
    """One salary or rent payment. The money is its expense line; this keeps which days it covered."""
    id: Optional[int] = Field(default=None, primary_key=True)
    expense_id: int = Field(foreign_key="expense.id", unique=True)
    driver_id: Optional[int] = Field(default=None, foreign_key="driver.id")
    hire_id: Optional[int] = Field(default=None, foreign_key="hire.id")
    from_date: Optional[dt.date] = None  # empty: no new days, only an amount carried over
    to_date: dt.date
    days: float
    rate: float  # per day, as it was then
    due: float  # earned for these days


class Bill(SQLModel, table=True):
    """A photo of a bill. Not in TABLES: it has its own screen and is not in the Excel files."""
    __table_args__ = {"sqlite_autoincrement": True}  # a number is never given to another photo
    id: Optional[int] = Field(default=None, primary_key=True)
    expense_id: int = Field(foreign_key="expense.id", index=True)
    kind: str
    data: bytes


class ActionPlanBase(Input):
    department: str
    responsible_person: str = ""
    phone: str = ""
    strength: int = Field(default=0, ge=0, le=MOST)
    from_date: Optional[dt.date] = None
    to_date: Optional[dt.date] = None
    from_location: str = ""
    pick_time: Optional[dt.time] = None
    two_wh: int = Field(default=0, ge=0, le=MOST)
    four_wh: int = Field(default=0, ge=0, le=MOST)
    bus: int = Field(default=0, ge=0, le=MOST)
    remarks: str = ""

    _dept = field_validator("department")(_required)


class ActionPlan(ActionPlanBase, table=True):
    __tablename__ = "action_plan"
    id: Optional[int] = Field(default=None, primary_key=True)


class StayLocationBase(Input):
    name: str = Field(unique=True)
    capacity: int = Field(default=0, ge=0, le=MOST)

    _name = field_validator("name")(_required)


class StayLocation(StayLocationBase, table=True):
    __tablename__ = "stay_location"
    id: Optional[int] = Field(default=None, primary_key=True)


ATTENDANCE = ["Present", "Half day", "Leave", "Absent"]


class AttendanceBase(Input):
    date: dt.date
    driver_id: int = Field(foreign_key="driver.id")
    status: str
    remarks: str = ""

    _status = field_validator("status")(lambda v: _one_of(v, ATTENDANCE))


class Attendance(AttendanceBase, table=True):
    __table_args__ = (UniqueConstraint("driver_id", "date"),)
    id: Optional[int] = Field(default=None, primary_key=True)


class AuditLog(SQLModel, table=True):
    """History of changes. Rows are only ever added, never edited or deleted by the app."""
    __tablename__ = "audit_log"
    id: Optional[int] = Field(default=None, primary_key=True)
    at: NaiveDatetime  # local time of the office PC
    action: str
    what: str
    record_id: int
    title: str = ""
    changes: str = ""
    computer: str = ""


# api name -> (input model, table, date column used by from/to filters)
TABLES = {
    "vehicles": (VehicleBase, Vehicle, None),
    "drivers": (DriverBase, Driver, "joined_on"),
    "trips": (GuestTripBase, GuestTrip, "date"),
    "expenses": (ExpenseBase, Expense, "date"),
    "money-entries": (MoneyEntryBase, MoneyEntry, "date"),
    "action-plan": (ActionPlanBase, ActionPlan, "from_date"),
    "stay-locations": (StayLocationBase, StayLocation, None),
    "attendance": (AttendanceBase, Attendance, "date"),
    "vehicle-register": (VehicleUseBase, VehicleUse, "date"),
    "demo-sessions": (DemoSessionBase, DemoSession, "date"),
    "expense-categories": (ExpenseCategoryBase, ExpenseCategory, None),
    "departments": (DepartmentBase, Department, None),
    "hires": (HireBase, Hire, "start_date"),
}
