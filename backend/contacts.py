"""Names and phone numbers already typed anywhere, so the next form can fill the phone from the name (and the name from the phone)."""
import re

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from db import get_session
from models import ActionPlan, DemoSession, Department, Driver, Expense, GuestTrip, Vehicle, VehicleUse

router = APIRouter(prefix="/api")

# (table, name column, phone column); later ones count as more recent when a name has several numbers
SOURCES = [
    (ActionPlan, "responsible_person", "phone"),
    (Expense, "paid_to", "phone"),
    (Driver, "name", "phone"),
    (GuestTrip, "guest_name", "guest_phone"),
    (DemoSession, "team_person", "team_phone"),
    (Vehicle, "rider_name", "rider_phone"),
]


def _ten(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return digits[-10:] if len(digits) > 10 else digits


@router.get("/contacts")
def contacts(session: Session = Depends(get_session)):
    seen: dict[tuple[str, str], dict] = {}
    for table, name_col, phone_col in SOURCES:
        name, phone = getattr(table, name_col), getattr(table, phone_col)
        for n, p in session.exec(select(name, phone).where(name != "").where(phone != "").order_by(table.id)).all():
            n, p = (n or "").strip(), (p or "").strip()
            if n and len(_ten(p)) >= 10:  # a part of a number is no use to fill in
                key = (" ".join(n.lower().split()), _ten(p))
                seen.pop(key, None)  # re-insert: moves it to the end, the most recent
                seen[key] = {"name": n, "phone": p}
    return list(seen.values())


def _key(text: str) -> str:
    return " ".join((text or "").upper().split())


def department_in_master(session: Session, typed: str, old: str = "") -> str:
    """The master's spelling of a typed department (capitals and spaces do not matter). Empty stays empty.
    A switched-off department takes no new records, but a record that already has it keeps it."""
    if not typed:
        return typed
    found = next((d for d in session.exec(select(Department)).all() if _key(d.name) == _key(typed)), None)
    if not found or (not found.active and _key(typed) != _key(old)):
        raise HTTPException(422, f"Department '{typed}' is not in the Department Master.")
    return found.name


def add_department(session: Session, typed: str) -> str:
    """For Excel import: a department missing from the master is added to it."""
    found = next((d for d in session.exec(select(Department)).all() if _key(d.name) == _key(typed)), None)
    if found:
        return found.name
    row = Department(name=" ".join(typed.split()))
    session.add(row)
    session.flush()
    return row.name


def check_department_change(session: Session, row, item):
    """Row is None for a new department. A rename moves the expenses and Action plan rows with it."""
    if any(_key(d.name) == _key(item.name) and (not row or d.id != row.id) for d in session.exec(select(Department)).all()):
        raise HTTPException(409, "This department already exists.")
    if row and item.name != row.name:
        for table in (Expense, ActionPlan, Vehicle, VehicleUse):
            for line in session.exec(select(table).where(table.department != "")).all():
                if _key(line.department) == _key(row.name):
                    line.department = item.name
                    session.add(line)
