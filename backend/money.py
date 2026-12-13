"""Money rules. Balance in hand = advances - POs, as on the office sheet. Expenses in no PO are shown apart."""
import datetime as dt
import re
import threading
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import update
from sqlmodel import Session, select

import history
from db import get_session
from models import Expense, ExpenseCategory, MoneyEntry

router = APIRouter(prefix="/api/money", tags=["money"])
# shortcut: one lock in one process, so two saves cannot both spend the last rupees.
lock = threading.Lock()


def pick_advance(session: Session, amount: float, skip: int = None):
    """Every payment comes out of an advance: the oldest that covers it, else the oldest with anything left,
    else the newest. None only when no advance has been entered."""
    advances = [e for e in session.exec(select(MoneyEntry).where(MoneyEntry.kind == "Advance")
                                        .order_by(MoneyEntry.date, MoneyEntry.id)).all() if e.id != skip]
    if not advances:
        return None
    used = {e.id: 0.0 for e in advances}
    for x in session.exec(select(Expense).where(Expense.advance_id.in_(used))).all():
        used[x.advance_id] += x.amount
    left = {e.id: round(e.amount - used[e.id], 2) for e in advances}
    found = (next((e for e in advances if left[e.id] >= amount), None)
             or next((e for e in advances if left[e.id] > 0), None) or advances[-1])
    return found.id


def next_po_no(session: Session) -> str:
    """PO-001, PO-002, ... Numbers typed by hand in another shape are left out of the count."""
    found = [re.fullmatch(r"PO-(\d+)", e.po_no, re.IGNORECASE)
             for e in session.exec(select(MoneyEntry).where(MoneyEntry.kind == "PO")).all()]
    return f"PO-{max((int(x[1]) for x in found if x), default=0) + 1:03d}"


def balance(session: Session) -> dict:
    entries = session.exec(select(MoneyEntry)).all()
    expenses = session.exec(select(Expense)).all()
    advance = sum(e.amount for e in entries if e.kind == "Advance")
    billed = sum(e.amount for e in entries if e.kind == "PO")
    unbilled = sum(x.amount for x in expenses if x.po_id is None)
    return {
        "advance": round(advance, 2),
        "billed": round(billed, 2),
        "unbilled": round(unbilled, 2),
        "spent": round(billed + unbilled, 2),
        "balance": round(advance - billed, 2),
    }


def _lines(session: Session, po_id: int):
    return session.exec(select(Expense).where(Expense.po_id == po_id)).all()


def _paid_from(session: Session, advance_id: int):
    return session.exec(select(Expense).where(Expense.advance_id == advance_id)).all()


def check_category(session: Session, name: str, old: str = ""):
    """A switched-off category stays on the expenses that have it, but takes no new ones."""
    found = session.exec(select(ExpenseCategory).where(ExpenseCategory.name == name)).first()
    if not found or (not found.active and name != old):
        raise HTTPException(422, f"Header '{name}' is not in the Expense Header Master.")


def check_advance(session: Session, advance_id):
    if advance_id is not None:
        entry = session.get(MoneyEntry, advance_id)
        if entry is None or entry.kind != "Advance":
            raise HTTPException(409, "That advance no longer exists. Reload the page.")


def check_entry_change(session: Session, entry: MoneyEntry, new):
    if new.kind != "Advance" and _paid_from(session, entry.id):
        raise HTTPException(409, "Expenses are paid from this advance, so its type cannot change.")
    if _lines(session, entry.id) and (new.amount != entry.amount or new.kind != entry.kind):
        raise HTTPException(409, "This PO has expense lines, so its amount and type cannot change.")


def release_lines(session: Session, entry: MoneyEntry):
    """Deleting a PO makes its lines unbilled; deleting an advance moves its expenses to another one."""
    for line in _paid_from(session, entry.id):
        line.advance_id = pick_advance(session, line.amount, skip=entry.id)
        session.add(line)
    for line in _lines(session, entry.id):
        line.po_id = None
        session.add(line)
    session.flush()


def follow_lines(session: Session, po_id: int):
    """After a billed expense changes or goes: the PO total is the sum of what is left in it."""
    session.flush()
    entry = session.get(MoneyEntry, po_id)
    lines = _lines(session, po_id)
    if not lines:
        session.delete(entry)
        return True
    else:
        entry.amount = round(sum(x.amount for x in lines), 2)
        if entry.amount <= 0:
            raise HTTPException(409, "Not saved: its PO would add up to zero. Delete the PO first.")
        session.add(entry)
    return False


class MakePO(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    expense_ids: list[int] = Field(min_length=1)
    po_no: str = ""  # empty: the next number
    date: Optional[dt.date] = None
    note: str = ""


class RemoveFromPO(BaseModel):
    expense_id: int


@router.post("/remove-from-po")
def remove_from_po(body: RemoveFromPO, session: Session = Depends(get_session)):
    """Takes one line out of its PO; it becomes unbilled again. A PO left with no lines is removed."""
    with lock:
        line = session.get(Expense, body.expense_id)
        if line is None:
            raise HTTPException(404, "This expense no longer exists. Reload the page.")
        po_id = line.po_id
        if po_id is None:
            raise HTTPException(409, "This expense is not in a PO. Reload the page.")
        po = session.get(MoneyEntry, po_id)
        line.po_id = None
        session.add(line)  # the history hook notes the change on the expense
        money_left = follow_lines(session, po_id)
        session.commit()
        return {"po_removed": money_left, "po_no": po.po_no if po else ""}


class AddToPO(BaseModel):
    po_id: int
    expense_ids: list[int] = Field(min_length=1)


@router.post("/add-to-po")
def add_to_po(body: AddToPO, session: Session = Depends(get_session)):
    """Puts unbilled expenses into a PO that exists; its total becomes the sum of its lines."""
    with lock:
        po = session.get(MoneyEntry, body.po_id)
        if po is None or po.kind != "PO":
            raise HTTPException(404, "This PO no longer exists. Reload the page.")
        ids = set(body.expense_ids)
        lines = session.exec(select(Expense).where(Expense.id.in_(ids))).all()
        if len(lines) != len(ids):
            raise HTTPException(404, "Some of these expenses no longer exist. Reload the page.")
        # Only unbilled lines are claimed, so two people cannot bill the same line.
        claimed = session.exec(
            update(Expense).where(Expense.id.in_(ids), Expense.po_id.is_(None)).values(po_id=po.id)
        )
        if claimed.rowcount != len(ids):
            session.rollback()
            raise HTTPException(409, "Some of these expenses are already in a PO. Reload the page.")
        # The update above does not go through the history hook, so note each line here.
        for line in lines:
            history.record(session.connection(), session.info.get("who", ""), "Edited", "Expense", line.id,
                           f"{line.date:%d-%m-%Y} {line.category} ₹{history._num(line.amount)} {line.paid_to}".strip(),
                           f"PO: (empty) → {po.po_no}")
        session.expire_all()
        follow_lines(session, po.id)
        session.commit()
        session.refresh(po)
        return po


@router.get("/balance")
def get_balance(session: Session = Depends(get_session)):
    return balance(session)


@router.post("/make-po", status_code=201)
def make_po(body: MakePO, session: Session = Depends(get_session)):
    with lock:  # no edit may slip in between adding up the lines and saving the PO
        ids = set(body.expense_ids)
        lines = session.exec(select(Expense).where(Expense.id.in_(ids))).all()
        if len(lines) != len(ids):
            raise HTTPException(404, "Some of these expenses no longer exist. Reload the page.")
        total = round(sum(x.amount for x in lines), 2)
        if total <= 0:
            raise HTTPException(409, "The selected expenses add up to zero.")
        po_no = body.po_no or next_po_no(session)
        entry = MoneyEntry(date=body.date or dt.date.today(), kind="PO", amount=total,
                           po_no=po_no, note=body.note)
        session.add(entry)
        session.flush()
        # Only unbilled lines are claimed, so two people cannot bill the same line.
        claimed = session.exec(
            update(Expense).where(Expense.id.in_(ids), Expense.po_id.is_(None)).values(po_id=entry.id)
        )
        if claimed.rowcount != len(ids):
            session.rollback()
            raise HTTPException(409, "Some of these expenses are already in a PO. Reload the page.")
        # The update above does not go through the history hook, so note each line here.
        for line in lines:
            history.record(session.connection(), session.info.get("who", ""), "Edited", "Expense", line.id,
                           f"{line.date:%d-%m-%Y} {line.category} ₹{history._num(line.amount)} {line.paid_to}".strip(),
                           f"PO: (empty) → {po_no}")
        session.commit()
        session.refresh(entry)
        return entry
