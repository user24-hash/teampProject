"""Driver salary and hired-vehicle rent. What is left to pay = earned on unpaid days + carried over."""
import datetime as dt
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select

import export_xlsx
import history
import money
from db import get_session
from models import Attendance, Driver, Expense, Hire, HireDay, MoneyEntry, Payment, Vehicle, advance_label

router = APIRouter(prefix="/api/pay", tags=["pay"])
WORKED = {"Present": 1, "Half day": 0.5}
DAYS_IN_MONTH = 30


def payments_of(session: Session, driver_id=None, hire_id=None):
    where = Payment.driver_id == driver_id if driver_id else Payment.hire_id == hire_id
    return session.exec(select(Payment).where(where).order_by(Payment.to_date, Payment.id)).all()


def check_attendance_open(session: Session, driver_ids, date: dt.date):
    paid = session.exec(select(Payment).where(Payment.driver_id.in_(set(driver_ids)), Payment.from_date <= date,
                                              Payment.to_date >= date)).first()
    if paid:
        name = session.get(Driver, paid.driver_id).name
        raise HTTPException(409, f"Not changed: salary of {name} is paid for {date:%d-%m-%Y}. "
                                 "Delete that salary expense first.")


def check_hire_overlap(session: Session, item, own_id: int = None):
    """One vehicle cannot be hired twice for the same day, or the day could be paid twice."""
    for other in session.exec(select(Hire).where(Hire.vehicle_id == item.vehicle_id)).all():
        if (other.id != own_id and other.start_date <= (item.end_date or dt.date.max)
                and item.start_date <= (other.end_date or dt.date.max)):
            raise HTTPException(409, f"Not saved: this vehicle is already hired from {other.start_date:%d-%m-%Y}. "
                                     'Fill "Returned on" there first.')


def check_expense_change(session: Session, row: Expense, item):
    if session.exec(select(Payment).where(Payment.expense_id == row.id)).first():
        if (item.category, item.paid_to, item.vehicle_no) != (row.category, row.paid_to, row.vehicle_no):
            raise HTTPException(409, "This is a salary or rent payment: its header, paid to and vehicle cannot change.")


def forget(session: Session, expense: Expense):
    """Before a salary or rent expense is deleted. Only the latest one, so no paid days fall in a gap."""
    payment = session.exec(select(Payment).where(Payment.expense_id == expense.id)).first()
    if not payment:
        return
    if payments_of(session, payment.driver_id, payment.hire_id)[-1].id != payment.id:
        raise HTTPException(409, "Not deleted: a later salary or rent payment exists. Delete that one first.")
    session.delete(payment)
    session.flush()


def _account(session: Session, up_to: dt.date, *, driver: Driver = None, hire: Hire = None) -> dict:
    """What one driver or hired vehicle has earned and not been paid, up to a date."""
    paid = payments_of(session, driver_id=driver and driver.id, hire_id=hire and hire.id)
    amounts = {x.id: x.amount for x in session.exec(
        select(Expense).where(Expense.id.in_([p.expense_id for p in paid]))).all()}
    carried = round(sum(p.due - amounts[p.expense_id] for p in paid), 2)
    paid_up_to = paid[-1].to_date if paid else None
    first = driver.salary_from if driver else hire.start_date
    start = paid_up_to + dt.timedelta(days=1) if paid_up_to else first
    end = min(up_to, hire.end_date) if hire and hire.end_date else up_to
    problem, days, unmarked, rate = "", 0, 0, 0.0
    if driver:
        if not driver.salary:
            problem = "Set the salary on the Drivers screen"
        elif not start:
            problem = 'Set "Count salary from" on the Drivers screen'
        else:
            rate = driver.salary / DAYS_IN_MONTH if driver.pay_basis == "Month" else driver.salary
    else:
        rate = hire.rent_per_day
    if start and start <= end:
        if driver:
            marks = session.exec(select(Attendance).where(
                Attendance.driver_id == driver.id, Attendance.date >= start, Attendance.date <= end)).all()
            days = sum(WORKED.get(m.status, 0) for m in marks)
            unmarked = (end - start).days + 1 - len(marks)
        else:
            days = len(session.exec(select(HireDay).where(
                HireDay.hire_id == hire.id, HireDay.date >= start, HireDay.date <= end)).all())
    earned = round(days * rate, 2)
    return {"paid_up_to": paid_up_to, "from_date": start if start and start <= end else None, "days": days,
            "rate": round(rate, 2), "earned": earned, "carried": carried, "to_pay": round(earned + carried, 2),
            "unmarked": unmarked, "problem": problem}


def _vehicle_no(session: Session, hire: Hire) -> str:
    return session.get(Vehicle, hire.vehicle_id).vehicle_no


@router.get("")
def overview(up_to: Optional[dt.date] = None, session: Session = Depends(get_session)):
    up_to = min(up_to or dt.date.today(), dt.date.today())
    drivers = {d.id: d for d in session.exec(select(Driver).order_by(Driver.name)).all()}
    hires = {h.id: h for h in session.exec(select(Hire).order_by(Hire.id)).all()}
    salary = []
    for d in drivers.values():
        account = _account(session, up_to, driver=d)
        # Regular drivers are paid by the company. Money already carried over still shows.
        if (d.kind == "New" and (d.active or account["to_pay"])) or account["carried"]:
            salary.append({"id": d.id, "name": d.name, "basis": d.pay_basis, "salary": d.salary, **account})
    rent = [{"id": h.id, "name": _vehicle_no(session, h), "rented_from": h.rented_from, "start_date": h.start_date,
             "end_date": h.end_date, **_account(session, up_to, hire=h)} for h in hires.values()]
    payments = []
    for p in session.exec(select(Payment).order_by(Payment.id.desc())).all():
        x = session.get(Expense, p.expense_id)
        advance = x.advance_id and session.get(MoneyEntry, x.advance_id)
        payments.append({
            "id": p.id, "driver_id": p.driver_id, "hire_id": p.hire_id, "kind": "salary" if p.driver_id else "rent", "date": x.date, "amount": x.amount,
            "name": drivers[p.driver_id].name if p.driver_id else _vehicle_no(session, hires[p.hire_id]),
            "from_date": p.from_date, "to_date": p.to_date, "days": p.days, "rate": p.rate,
            "paid_from": "To collect from Store" if x.from_store else
                         advance_label(advance.date, advance.amount, advance.note) if advance else "Not set"})
    return {"salary": salary, "rent": rent, "payments": payments}


class Pay(BaseModel):
    up_to: dt.date
    amount: float = Field(gt=0, allow_inf_nan=False)
    seen: float  # "to pay" as the screen showed it, so two people cannot pay the same money
    advance_id: Optional[int] = None
    from_store: bool = False


class Used(BaseModel):
    date: dt.date
    hire_id: int
    used: bool


def _month_marks(session: Session, month: str):
    """The marks of one month ("2026-12"), and its days."""
    try:
        first = dt.date.fromisoformat(f"{month}-01")
    except ValueError:
        raise HTTPException(422, "Month must look like 2026-12.")
    following = (first + dt.timedelta(days=31)).replace(day=1)
    days = [first + dt.timedelta(days=n) for n in range((following - first).days)]
    marks = session.exec(select(HireDay).where(HireDay.date >= first, HireDay.date < following)).all()
    return marks, days


@router.get("/hire-days")
def hire_days(month: str, session: Session = Depends(get_session)):
    return [{"hire_id": x.hire_id, "date": x.date} for x in _month_marks(session, month)[0]]


@router.get("/hire-month.xlsx")
def hire_month_excel(month: str, session: Session = Depends(get_session)):
    marks, days = _month_marks(session, month)
    used = {(x.hire_id, x.date) for x in marks}
    rows = []
    for h in session.exec(select(Hire).order_by(Hire.id)).all():
        if h.start_date <= days[-1] and (not h.end_date or h.end_date >= days[0]):
            own = ["P" if (h.id, day) in used else "" for day in days]
            rows.append([_vehicle_no(session, h), h.rented_from, *own, own.count("P")])
    columns = ["Vehicle no.", "Rented from", *[str(day.day) for day in days], "Days present"]
    content = export_xlsx.workbook([{"title": month, "columns": columns, "rows": rows}])
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="hired-vehicles-{month}.xlsx"'})


@router.post("/hire-days")
def mark_used(body: Used, session: Session = Depends(get_session)):
    with money.lock:
        hire = session.get(Hire, body.hire_id)
        if hire is None:
            raise HTTPException(404, "This hire no longer exists. Reload the page.")
        if body.date > dt.date.today() or body.date < hire.start_date or (hire.end_date and body.date > hire.end_date):
            raise HTTPException(409, "Not marked: the vehicle was not hired on that day, or the day has not come.")
        if session.exec(select(Payment).where(Payment.hire_id == hire.id, Payment.from_date <= body.date,
                                              Payment.to_date >= body.date)).first():
            raise HTTPException(409, "Not changed: rent is paid for that day. Delete that rent expense first.")
        found = session.exec(select(HireDay).where(HireDay.hire_id == hire.id, HireDay.date == body.date)).first()
        if body.used != bool(found):
            if found:
                session.delete(found)
            else:
                session.add(HireDay(hire_id=hire.id, date=body.date))
            history.record(session.connection(), session.info.get("who", ""), "Edited", "Hired vehicle", hire.id,
                           history._title(session.connection(), hire),
                           f"{body.date:%d-%m-%Y}: {'used' if body.used else 'not used'}")
            session.commit()
        return {"used": body.used}


@router.post("/{kind}/{item_id}", status_code=201)
def make_payment(kind: Literal["salary", "rent"], item_id: int, body: Pay, session: Session = Depends(get_session)):
    with money.lock:
        item = session.get(Driver if kind == "salary" else Hire, item_id)
        if item is None:
            raise HTTPException(404, "It no longer exists. Reload the page.")
        if kind == "salary" and item.kind != "New" and not payments_of(session, driver_id=item.id):
            raise HTTPException(409, f"{item.name} is a Regular driver, paid by the company.")
        if body.up_to > dt.date.today():
            raise HTTPException(409, "The date cannot be in the future.")
        account = _account(session, body.up_to, **{"driver" if kind == "salary" else "hire": item})
        if account["problem"]:
            raise HTTPException(409, account["problem"] + ".")
        if account["paid_up_to"] and body.up_to < account["paid_up_to"]:
            raise HTTPException(409, f"Already paid up to {account['paid_up_to']:%d-%m-%Y}. Choose that date or later.")
        if abs(account["to_pay"] - body.seen) > 0.001:
            raise HTTPException(409, "The amount to pay has changed. Close this and open it again.")
        if body.advance_id and body.from_store:
            raise HTTPException(422, "Choose an advance or Store, not both.")
        money.check_advance(session, body.advance_id)
        advance_id = body.advance_id or (None if body.from_store else money.pick_advance(session, body.amount))
        period = (f"{account['from_date']:%d-%m-%Y} to {body.up_to:%d-%m-%Y} ({account['days']:g} days)"
                  if account["from_date"] else "amount carried over")
        if kind == "salary":
            line = {"category": "Driver Salary", "paid_to": item.name, "particulars": f"Salary {period}"}
        else:
            vehicle = session.get(Vehicle, item.vehicle_id)
            line = {"category": "Vehicle Rent", "paid_to": item.rented_from, "vehicle_no": vehicle.vehicle_no,
                    "wheels": vehicle.wheels, "particulars": f"Rent {period}"}
        expense = Expense(date=dt.date.today(), amount=body.amount, advance_id=advance_id,
                          from_store=body.from_store, **line)
        session.add(expense)
        session.flush()
        session.add(Payment(expense_id=expense.id, driver_id=item.id if kind == "salary" else None,
                            hire_id=item.id if kind == "rent" else None, from_date=account["from_date"],
                            to_date=body.up_to, days=account["days"], rate=account["rate"], due=account["earned"]))
        session.commit()
        return {"expense_id": expense.id}
