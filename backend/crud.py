"""One add / list / edit / delete / Excel export router, used for every table."""
import datetime as dt
import hashlib
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

import bookings
import contacts
import fuel
import export_xlsx
import money
import pay
from db import get_session
from models import (FIXED_CATEGORIES, PAY_CATEGORIES, ExpenseCategory, Hire, HireDay, Payment,
                    ActionPlan, Attendance, Bill, DemoSession, Department, Driver, Expense, GuestTrip, MoneyEntry, StayLocation, Vehicle,
                    VehicleUse, norm_vehicle)
from reports import key


def revision(row) -> str:
    """A fingerprint of a row, so a save from an out-of-date screen can be refused."""
    text = json.dumps(row.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def check_not_used(session: Session, row):
    """Refuses to delete a vehicle or driver that other records still refer to."""
    uses = {}
    if isinstance(row, Vehicle):
        uses["guest trip(s)"] = len(session.exec(select(GuestTrip).where(GuestTrip.vehicle_id == row.id)).all())
        uses["demo session(s)"] = len(session.exec(select(DemoSession).where(DemoSession.vehicle_id == row.id)).all())
        uses["hire(s)"] = len(session.exec(select(Hire).where(Hire.vehicle_id == row.id)).all())
        uses["vehicle register line(s)"] = len(session.exec(select(VehicleUse).where(VehicleUse.vehicle_id == row.id)).all())
        uses["expense line(s)"] = sum(norm_vehicle(x.vehicle_no) == row.vehicle_no
                                      for x in session.exec(select(Expense)).all())
    if isinstance(row, Driver):
        uses["guest trip(s)"] = len(session.exec(select(GuestTrip).where(GuestTrip.driver_id == row.id)).all())
        uses["demo session(s)"] = len(session.exec(select(DemoSession).where(DemoSession.driver_id == row.id)).all())
        uses["vehicle register line(s)"] = len(session.exec(select(VehicleUse).where(VehicleUse.driver_id == row.id)).all())
        uses["salary payment(s)"] = len(session.exec(select(Payment).where(Payment.driver_id == row.id)).all())
        uses["vehicle(s)"] = len(session.exec(select(Vehicle).where(Vehicle.driver_id == row.id)).all())
        uses["attendance day(s) (untick Active instead)"] = len(
            session.exec(select(Attendance).where(Attendance.driver_id == row.id)).all())
    if isinstance(row, ExpenseCategory):
        if row.name in FIXED_CATEGORIES:
            raise HTTPException(409, f"Cannot delete: the app needs the header '{row.name}'.")
        uses["expense line(s) (switch it off instead)"] = len(
            session.exec(select(Expense).where(Expense.category == row.name)).all())
    if isinstance(row, VehicleUse):
        uses["expense(s) of this trip (delete them or clear their Trip first)"] = len(
            session.exec(select(Expense).where(Expense.trip_id == row.id)).all())
    if isinstance(row, Department):
        uses["expense line(s)"] = sum(key(x.department) == key(row.name) for x in session.exec(select(Expense)).all())
        uses["Action plan row(s)"] = sum(key(x.department) == key(row.name) for x in session.exec(select(ActionPlan)).all())
        uses["vehicle(s)"] = sum(key(x.department) == key(row.name) for x in session.exec(select(Vehicle)).all())
        uses["Vehicle Register trip(s)"] = sum(key(x.department) == key(row.name) for x in session.exec(select(VehicleUse)).all())
    if isinstance(row, Hire):
        uses["rent payment(s)"] = len(session.exec(select(Payment).where(Payment.hire_id == row.id)).all())
    found = " and ".join(f"{n} {what}" for what, n in uses.items() if n)
    if found:
        hint = " (untick Active instead)" if isinstance(row, Department) else ""
        raise HTTPException(409, f"Cannot delete: it is used in {found}{hint}.")


class StatusChange(BaseModel):
    status: Literal["Pending", "Done", "Cancelled"]


def follow_rename(session: Session, row, item):
    """Teams point to a stay location, and salary lines to a driver, by name. Move them with a rename."""
    if isinstance(row, StayLocation):
        table, field, where = ActionPlan, "from_location", []
    elif isinstance(row, Driver):
        table, field, where = Expense, "paid_to", [Expense.category == "Driver Salary"]
    else:
        return
    old = key(row.name)
    others = session.exec(select(type(row)).where(type(row).id != row.id)).all()
    if key(item.name) == old or any(key(other.name) == old for other in others):
        return  # the old name still means somebody else
    for line in session.exec(select(table).where(*where)).all():
        if key(getattr(line, field)) == old:
            setattr(line, field, item.name)
            session.add(line)


def check_category_change(session: Session, row, item):
    """Row is None for a new category."""
    others = session.exec(select(ExpenseCategory)).all()
    if any(x.name.lower() == item.name.lower() and (not row or x.id != row.id) for x in others):
        raise HTTPException(409, "This header already exists.")
    if not row:
        return
    if row.name in FIXED_CATEGORIES and (item.name != row.name or item.unit != row.unit):
        raise HTTPException(409, f"The app needs '{row.name}' as it is: its name and unit cannot change.")
    if row.name in PAY_CATEGORIES and not item.active:
        raise HTTPException(409, f"'{row.name}' cannot be switched off: payments use it.")
    if item.name != row.name:  # expenses refer to it by name, so they move with it
        for line in session.exec(select(Expense).where(Expense.category == row.name)).all():
            line.category = item.name
            session.add(line)


def _commit(session: Session):
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        text = str(error.orig)
        if "UNIQUE" in text:
            raise HTTPException(409, "This already exists (vehicle numbers and location names must be unique; one attendance mark per driver per day).")
        raise HTTPException(409, "This record is used elsewhere, or points to a record that does not exist.")


def _same(value, wanted: str) -> bool:
    """Does a stored value equal a filter's text? Numbers are compared as numbers: 500 is 500.0."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return value == float(wanted)
        except ValueError:
            return False
    return str(value) == wanted


def _rows(session, table, date_field, params):
    rows = session.exec(select(table).order_by(table.id)).all()
    q = (params.get("q") or "").lower()
    # Search what the screen shows (car numbers and names), not the stored id numbers.
    shown = dict(zip((row.id for row in rows), export_xlsx.readable(session, table, rows)[1])) if q else {}
    fields = [f for f in table.model_fields if f != "id"]
    start, end = params.get("from"), params.get("to")
    result = []
    for row in rows:
        data = row.model_dump()
        if q and not any(q in str(v).lower() for f, v in zip(fields, shown[row.id])
                         if v is not None and not isinstance(data[f], bool)):
            continue
        if any(not _same(data[k], v) for k, v in params.items() if k in data and v != ""):
            continue
        paid = params.get("paid_from")
        if paid and table is Expense:
            source = "store" if row.from_store else str(row.advance_id or "none")
            if source != paid:
                continue
        if date_field and (start or end):
            day = data[date_field].isoformat() if data[date_field] else ""
            if not day or (start and day < start) or (end and day > end):
                continue
        result.append(row)
    return result


def make_crud_router(name, base, table, date_field):
    router = APIRouter(prefix=f"/api/{name}", tags=[name])

    def find(session, item_id):
        row = session.get(table, item_id)
        if row is None:
            raise HTTPException(404, "Not found. It may have been deleted by someone else.")
        return row

    @router.get("")
    def list_items(request: Request, session: Session = Depends(get_session)):
        rows = _rows(session, table, date_field, request.query_params)
        return [{**row.model_dump(mode="json"), "rev": revision(row)} for row in rows]

    def download(content, media_type, extension):
        filename = f"{name}-{dt.date.today()}.{extension}"
        return Response(content, media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    # The download follows the same search and filters as the list on screen.
    @router.get("/export.xlsx")
    def export_excel(request: Request, session: Session = Depends(get_session)):
        rows = _rows(session, table, date_field, request.query_params)
        columns, values = export_xlsx.readable(session, table, rows)
        content = export_xlsx.workbook([{"title": name, "columns": columns, "rows": values}])
        return download(content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx")

    @router.post("", status_code=201)
    def create_item(item: base, session: Session = Depends(get_session)):
        row = table(**item.model_dump())
        with money.lock:
            if table is ExpenseCategory:
                check_category_change(session, None, item)
            if table is Department:
                contacts.check_department_change(session, None, item)
            if table in (ActionPlan, Vehicle, VehicleUse):
                row.department = contacts.department_in_master(session, row.department)
            if table is MoneyEntry and row.kind == "PO" and not row.po_no:
                row.po_no = money.next_po_no(session)
            if table in (GuestTrip, DemoSession):
                bookings.check(session, item, table)
            if table is VehicleUse:
                fuel.check_reading(session, item)
                bookings.check_given(session, item)
                row.wheels = session.get(Vehicle, item.vehicle_id).wheels
                if row.wheels != "4W":
                    row.driver_id = None
            if table is Hire:
                pay.check_hire_overlap(session, item)
            if table is Attendance:
                pay.check_attendance_open(session, [item.driver_id], item.date)
            if table is Expense:
                money.check_category(session, item.category)
                row.department = contacts.department_in_master(session, row.department)
                fuel.check_trip(session, row)
                money.check_advance(session, item.advance_id)
                if not row.advance_id and not row.from_store:
                    row.advance_id = money.pick_advance(session, row.amount)
            session.add(row)
            _commit(session)
        session.refresh(row)
        return row

    @router.put("/{item_id}")
    def update_item(item_id: int, item: base, rev: str | None = None, session: Session = Depends(get_session)):
        with money.lock:  # read, check and save in one turn (the balance rule)
            row = find(session, item_id)
            if rev and rev != revision(row):
                raise HTTPException(409, "Someone else changed this after you opened it. Close this form and open it again.")
            if table is MoneyEntry:
                money.check_entry_change(session, row, item)
                if item.kind == "PO" and not item.po_no:
                    item.po_no = row.po_no or money.next_po_no(session)
            if table is Expense:
                money.check_category(session, item.category, row.category)
                item.department = contacts.department_in_master(session, item.department, row.department)
                fuel.check_trip(session, item)
                pay.check_expense_change(session, row, item)
                money.check_advance(session, item.advance_id)
                if not item.advance_id and not item.from_store:
                    item.advance_id = row.advance_id or money.pick_advance(session, item.amount)
            if table is Vehicle and item.vehicle_no != row.vehicle_no:
                # Expenses refer to vehicles by number, so they move with it.
                for line in session.exec(select(Expense)).all():
                    if norm_vehicle(line.vehicle_no) == row.vehicle_no:
                        line.vehicle_no = item.vehicle_no
                        session.add(line)
            if table is ExpenseCategory:
                check_category_change(session, row, item)
            if table is Department:
                contacts.check_department_change(session, row, item)
            if table in (ActionPlan, Vehicle, VehicleUse):
                item.department = contacts.department_in_master(session, item.department, row.department)
            if table is Attendance:
                pay.check_attendance_open(session, [row.driver_id], row.date)
                pay.check_attendance_open(session, [item.driver_id], item.date)
            if table is Hire and item.vehicle_id != row.vehicle_id and pay.payments_of(session, hire_id=row.id):
                raise HTTPException(409, "Rent has been paid for this hire, so its vehicle cannot change.")
            if table in (GuestTrip, DemoSession) and bookings.moved(row, item):
                bookings.check(session, item, table, row.id)
            if table is VehicleUse:
                fuel.check_reading(session, item)
            if table is VehicleUse and (row.vehicle_id, row.driver_id, row.date, row.time_in) != (item.vehicle_id, item.driver_id, item.date, item.time_in):
                bookings.check_given(session, item, row.id)
            if table is VehicleUse and (vehicle := session.get(Vehicle, item.vehicle_id)):
                item.wheels = vehicle.wheels
                if vehicle.wheels != "4W":
                    item.driver_id = None
            if table is Hire:
                pay.check_hire_overlap(session, item, row.id)
            follow_rename(session, row, item)
            row.sqlmodel_update(item.model_dump())
            session.add(row)
            if table is Expense and row.po_id:
                money.follow_lines(session, row.po_id)
            _commit(session)
            session.refresh(row)
            return row

    @router.delete("/{item_id}", status_code=204)
    def delete_item(item_id: int, rev: str | None = None, session: Session = Depends(get_session)):
        with money.lock:
            row = find(session, item_id)
            if rev and rev != revision(row):
                raise HTTPException(409, "Not deleted: someone else changed this entry. Check it, then delete again.")
            if table is MoneyEntry:
                money.release_lines(session, row)
            check_not_used(session, row)
            if table is Attendance:
                pay.check_attendance_open(session, [row.driver_id], row.date)
            if table is Expense:
                pay.forget(session, row)
            if table is Hire:
                session.exec(delete(HireDay).where(HireDay.hire_id == row.id))
            po_id = row.po_id if table is Expense else None
            if table is Expense:
                session.exec(delete(Bill).where(Bill.expense_id == row.id))
            session.delete(row)
            if po_id:
                money.follow_lines(session, po_id)
            _commit(session)

    if table in (GuestTrip, DemoSession):
        # Changes only the status, so a screen opened earlier cannot overwrite anything else.
        @router.patch("/{item_id}/status")
        def set_status(item_id: int, change: StatusChange, session: Session = Depends(get_session)):
            with money.lock:
                row = find(session, item_id)
                reopened = change.status != row.status
                row.status = change.status
                if reopened:
                    bookings.check(session, row, table, row.id)
                session.add(row)
                _commit(session)
            session.refresh(row)
            return row

    return router
