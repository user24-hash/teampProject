import datetime as dt
import io
import re

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from sqlmodel import Session, select

from models import TABLES, AuditLog, Driver, MoneyEntry, Vehicle, advance_label


def workbook(tables) -> bytes:
    book = Workbook()
    book.remove(book.active)
    used = set()
    for t in tables:
        name = t["title"][:31]
        n = 2
        while name.lower() in used:
            name, n = f"{t['title'][:28]} {n}", n + 1
        used.add(name.lower())
        sheet = book.create_sheet(name)
        rows = [t["columns"], *t["rows"]] + ([t["total"]] if t.get("total") else [])
        for row in rows:
            sheet.append([ILLEGAL_CHARACTERS_RE.sub(" ", v) if isinstance(v, str) else v for v in row])
        for row in sheet.iter_rows():
            for cell in row:
                # Typed text starting with "=" must stay text, not become a formula.
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    cell.data_type = "s"
                # Report dates become real Excel dates, shown the same way as on screen.
                elif isinstance(cell.value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", cell.value):
                    try:
                        cell.value = dt.date.fromisoformat(cell.value)
                    except ValueError:
                        pass  # typed text such as "2026-13-01" stays text
                if isinstance(cell.value, dt.datetime):
                    cell.number_format = "dd-mm-yyyy hh:mm"
                elif isinstance(cell.value, dt.date):
                    cell.number_format = "dd-mm-yyyy"
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column in sheet.columns:
            width = max(len(str(c.value or "")) for c in column)
            sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 60)
        sheet.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def readable(session: Session, table, rows):
    """Column headings and values as a person reads them: names instead of internal id numbers."""
    vehicles = {v.id: v.vehicle_no for v in session.exec(select(Vehicle)).all()}
    drivers = {d.id: d.name for d in session.exec(select(Driver)).all()}
    entries = session.exec(select(MoneyEntry)).all()
    pos = {e.id: e.po_no for e in entries}
    advances = {e.id: advance_label(e.date, e.amount, e.note) for e in entries if e.kind == "Advance"}
    lookups = {"vehicle_id": ("Vehicle no.", vehicles), "driver_id": ("Driver", drivers), "po_id": ("PO no.", pos),
               "advance_id": ("Paid from advance", advances)}
    fields = [f for f in table.model_fields if f != "id"]
    columns = [lookups[f][0] if f in lookups else "To collect from Store" if f == "from_store" else "Header" if f == "category" else {"time_out": "Taken time", "time_in": "Return time"}[f] if f in ("time_out", "time_in") else f.replace("_", " ").capitalize()
               for f in fields]
    out = []
    for row in rows:
        data = row.model_dump()
        for field, (_, names) in lookups.items():
            if field in data:
                data[field] = names.get(data[field], "")
        out.append([("Yes" if v else "No") if isinstance(v, bool) else v for v in (data[f] for f in fields)])
    return columns, out


def all_tables(session: Session) -> bytes:
    tables = []
    for name, (_, table, _date) in TABLES.items():
        columns, rows = readable(session, table, session.exec(select(table).order_by(table.id)).all())
        tables.append({"title": name, "columns": columns, "rows": rows})
    columns = [f.capitalize() for f in AuditLog.model_fields]
    log = session.exec(select(AuditLog).order_by(AuditLog.id)).all()
    tables.append({"title": "history", "columns": columns, "rows": [[getattr(r, f) for f in AuditLog.model_fields] for r in log]})
    return workbook(tables)
