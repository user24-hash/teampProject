"""History of every add, edit and delete. It is written in the same transaction as the change.

There is no login, so it records the address of the computer that made the change, not a person.
"""
import datetime as dt

from fastapi import APIRouter, Depends, Response
from sqlalchemy import event, func, insert, inspect
from sqlmodel import Session, select

import export_xlsx
from db import get_session
from models import TABLES, Attendance, AuditLog, Driver, Hire, MoneyEntry, Vehicle, advance_label

router = APIRouter(prefix="/api/history", tags=["history"])

NAMES = {"vehicles": "Vehicle", "drivers": "Driver", "trips": "Guest trip", "expenses": "Expense",
         "money-entries": "Advance / PO", "action-plan": "Action plan", "stay-locations": "Stay location",
         "attendance": "Attendance", "vehicle-register": "Vehicle register",
         "demo-sessions": "Demo session",
         "expense-categories": "Expense header", "departments": "Department", "hires": "Hired vehicle"}
KINDS = {table: NAMES[name] for name, (_, table, _date) in TABLES.items()}
# Internal id columns are written to the history as the name they stand for.
LOOKUPS = {"vehicle_id": ("vehicle no.", Vehicle.__table__, "vehicle_no"),
           "driver_id": ("driver", Driver.__table__, "name"),
           "po_id": ("PO", MoneyEntry.__table__, "po_no")}


def _num(value):
    return f"{value:.2f}".removesuffix(".00")


def _show(connection, field, value):
    if value is None or value == "":
        return "(empty)"
    if field == "advance_id":
        t = MoneyEntry.__table__
        found = connection.execute(t.select().where(t.c.id == value)).mappings().first()
        return advance_label(found["date"], found["amount"], found["note"]) if found else f"#{value}"
    if field in LOOKUPS:
        _, table, column = LOOKUPS[field]
        found = connection.execute(table.select().where(table.c.id == value)).mappings().first()
        return (found and found[column]) or f"#{value}"
    if isinstance(value, dt.date):
        return f"{value:%d-%m-%Y}"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return _num(value)
    return str(value)


def _label(field):
    if field == "advance_id":
        return "paid from"
    if field in ("time_out", "time_in"):
        return "taken time" if field == "time_out" else "return time"
    if field == "category":
        return "header"
    if field == "from_store":
        return "to collect from Store"
    return LOOKUPS[field][0] if field in LOOKUPS else field.replace("_", " ")


def _title(connection, row):
    if isinstance(row, Hire):
        return f"{_show(connection, 'vehicle_id', row.vehicle_id)} hired {row.start_date:%d-%m-%Y}"
    if isinstance(row, Attendance):
        return f"{_show(connection, 'driver_id', row.driver_id)} {row.date:%d-%m-%Y}"
    for field in ("guest_name", "person_name", "vehicle_no", "department", "name", "location"):
        if hasattr(row, field) and getattr(row, field) and type(row).__name__ != "Expense":
            return getattr(row, field)
    if hasattr(row, "category"):
        return f"{row.date:%d-%m-%Y} {row.category} ₹{_num(row.amount)} {row.paid_to}".strip()
    return f"{row.kind} ₹{_num(row.amount)} {row.po_no} ({row.date:%d-%m-%Y})".replace("  ", " ")


def record(connection, who, action, what, record_id, title, changes):
    connection.execute(insert(AuditLog).values(
        at=dt.datetime.now().replace(microsecond=0), action=action, what=what, record_id=record_id,
        title=title, changes=changes, computer=who))


def _fields(connection, row):
    """Every filled value, so that a deleted record can be typed in again from the history."""
    parts = [f"{_label(f)}: {_show(connection, f, getattr(row, f))}"
             for f in type(row).model_fields if f != "id" and getattr(row, f) not in (None, "")
             and not (f == "from_store" and not row.from_store)]
    return "; ".join(parts)


@event.listens_for(Session, "before_flush")
def _never_reuse_numbers(session, _context, _instances):
    """SQLite gives a deleted last row's number to the next one, so an old screen could act on the wrong entry."""
    last = {}
    for row in session.new:
        what = KINDS.get(type(row))
        if not what or row.id is not None:
            continue
        if what not in last:
            connection = session.connection()
            used = connection.execute(select(func.max(type(row).__table__.c.id))).scalar()
            gone = connection.execute(select(func.max(AuditLog.record_id)).where(AuditLog.what == what)).scalar()
            last[what] = max(used or 0, gone or 0)
        last[what] += 1
        row.id = last[what]


@event.listens_for(Session, "after_flush")
def _write_history(session, _context):
    if session.info.get("no_history"):
        return
    connection, who = session.connection(), session.info.get("who", "")
    for action, rows in (("Added", session.new), ("Edited", session.dirty), ("Deleted", session.deleted)):
        for row in rows:
            what = KINDS.get(type(row))
            if not what:
                continue
            if action == "Edited":
                changes = []
                for field in type(row).model_fields:
                    past = inspect(row).attrs[field].history
                    if past.has_changes() and past.deleted and past.deleted != past.added:
                        old, new = past.deleted[0], past.added[0] if past.added else None
                        changes.append(f"{_label(field)}: {_show(connection, field, old)} → "
                                       f"{_show(connection, field, new)}")
                if not changes:
                    continue
                detail = "; ".join(changes)
            else:
                detail = _fields(connection, row)
            record(connection, who, action, what, row.id, _title(connection, row), detail)


def _entries(session, q, start, end):
    rows = session.exec(select(AuditLog).order_by(AuditLog.id.desc())).all()
    q = q.lower()
    return [r for r in rows
            if (not q or q in f"{r.action} {r.what} {r.title} {r.changes} {r.computer}".lower())
            and (not start or r.at.date() >= start) and (not end or r.at.date() <= end)]


COLUMNS = ["When", "Action", "Type", "Entry", "Details", "Computer"]


def as_table(rows):
    return {"title": "History", "columns": COLUMNS,
            "rows": [[f"{r.at:%d-%m-%Y %H:%M:%S}", r.action, r.what, r.title, r.changes, r.computer] for r in rows]}


@router.get("")
def list_history(q: str = "", start: dt.date | None = None, end: dt.date | None = None,
                 resource: str = "", record_id: int | None = None, session: Session = Depends(get_session)):
    rows = _entries(session, q, start, end)
    if record_id is None:
        return rows
    own = []
    for r in rows:  # newest first
        if r.record_id == record_id and r.what == NAMES.get(resource):
            own.append(r)
            if r.action == "Added":  # anything older belongs to a deleted entry that had the same number
                break
    return own


@router.get("/export.xlsx")
def export_history(q: str = "", start: dt.date | None = None, end: dt.date | None = None,
                   session: Session = Depends(get_session)):
    content = export_xlsx.workbook([as_table(_entries(session, q, start, end))])
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="history-{dt.date.today()}.xlsx"'})
