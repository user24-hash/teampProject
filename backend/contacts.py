"""Names and phone numbers already typed anywhere, so the next form can fill the phone from the name (and the name from the phone)."""
import re

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from db import get_session
from models import ActionPlan, DemoSession, Driver, Expense, GuestTrip

router = APIRouter(prefix="/api")

# (table, name column, phone column); later ones count as more recent when a name has several numbers
SOURCES = [
    (ActionPlan, "responsible_person", "phone"),
    (Expense, "paid_to", "phone"),
    (Driver, "name", "phone"),
    (GuestTrip, "guest_name", "guest_phone"),
    (DemoSession, "team_person", "team_phone"),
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
