"""First-time import by button: the blank format, and either it or the old workbook into an EMPTY app."""
import datetime as dt
import io
import re

import openpyxl
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import ValidationError
from sqlmodel import Session, select

import contacts
import history
import money
from db import engine
from import_excel import Importer, ImportStop, has_data, label, text
from models import (TABLES, ExpenseCategory, ActionPlan, ActionPlanBase, Driver, DriverBase, Expense, ExpenseBase,
                    GuestTrip, GuestTripBase, MoneyEntry, MoneyEntryBase, StayLocation, StayLocationBase,
                    Vehicle, VehicleBase, norm_vehicle)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_BYTES = 5 * 1024 * 1024
NOT_EMPTY = "Not imported: the app already has data. Import works only on an empty app."
YES_NO = ["Yes", "No"]


def col(heading, field, kind="text", required=False, example=""):
    """kind is "text", "date", "time", "number", "yesno", or the list of allowed words."""
    return {"heading": heading, "field": field, "kind": kind, "required": required, "example": example}


def _trips(direction, from_label, to_label):
    return [
        col(f"{direction} date", "date", "date", example="23-12-2026"),
        col("Time", "time", "time", example="14:30"),
        col("Mode", "mode", ["Train", "Flight", "Bus", "Road"]),
        col("Guest name", "guest_name", required=True, example="Maa Gargi"),
        col("Guests", "guest_count", "number", example="2"),
        col("Guest phone", "guest_phone"),
        col("Ticket no.", "ticket_no"),
        col(from_label, "from_place", example="Surat"),
        col(to_label, "to_place", example="Jalna"),
        col("Car needed", "needs_car", "yesno", example="Yes"),
        col("Car", "vehicle_id", example="A number from the Vehicles sheet"),
        col("Driver", "driver_id", example="A name from the Drivers sheet"),
        col("Status", "status", ["Pending", "Done", "Cancelled"]),
        col("Remarks", "remarks"),
    ]


# sheet name -> (input model, table, fixed values, columns). Read in this order: later sheets point at earlier ones.
SHEETS = {
    "Drivers": (DriverBase, Driver, {}, [
        col("Name", "name", required=True, example="Lakhan Ghayal"), col("Contact no.", "phone"),
        col("Kind", "kind", ["Regular", "New"]), col("Joined", "joined_on", "date"),
        col("Salary", "salary", "number", example="12000"), col("Per", "pay_basis", ["Month", "Day"]),
        col("Active", "active", "yesno"), col("Remarks", "remarks")]),
    "Vehicles": (VehicleBase, Vehicle, {}, [
        col("Type", "wheels", ["4W", "2W"], True), col("Vehicle no.", "vehicle_no", required=True, example="MH21BQ5859"),
        col("Model", "model"), col("From whom", "from_whom"),
        col("Driver", "driver_id", example="A name from the Drivers sheet"), col("Remarks", "remarks"),
        col("Department", "department", example="ACCOUNTS DEPTT")]),
    "Advances and POs": (MoneyEntryBase, MoneyEntry, {}, [
        col("Date", "date", "date", True, "05-12-2026"), col("Type", "kind", ["Advance", "PO"], True),
        col("Amount", "amount", "number", True, "50000"), col("PO no.", "po_no"), col("Note", "note")]),
    "Expenses": (ExpenseBase, Expense, {}, [
        col("Date", "date", "date", True, "05-12-2026"), col("Header", "category", "category", True),
        col("Department", "department", example="ACCOUNTS DEPTT"), col("Type", "wheels", ["2W", "4W"]), col("Vehicle no.", "vehicle_no", example="MH21BQ5859"),
        col("Quantity", "qty", "number", example="26.5"), col("Amount", "amount", "number", True, "3000"),
        col("Paid to", "paid_to"), col("Contact no.", "phone"),
        col("Remarks", "remarks"), col("PO no.", "po_id", example="A PO no. from Advances and POs"),
        col("Collect from Store", "from_store", "yesno", example="No"),
        col("Bill date", "bill_date", "date", example="03-12-2026")]),
    "Arrivals": (GuestTripBase, GuestTrip, {"direction": "Arrival"}, _trips("Arrival", "Coming from", "Arrival point")),
    "Departures": (GuestTripBase, GuestTrip, {"direction": "Departure"},
                   _trips("Departure", "Departure from", "Going to")),
    "Action Plan": (ActionPlanBase, ActionPlan, {}, [
        col("Department", "department", required=True, example="Kitchen"),
        col("Responsible person", "responsible_person"), col("Contact no.", "phone"),
        col("Strength", "strength", "number", example="12"), col("Pick-up from", "from_date", "date"),
        col("Till", "to_date", "date"), col("Location", "from_location"), col("Pick time", "pick_time", "time"),
        col("2W", "two_wh", "number"), col("4W", "four_wh", "number"), col("Bus", "bus", "number"),
        col("Remarks", "remarks")]),
    "Stay locations": (StayLocationBase, StayLocation, {}, [
        col("Location", "name", required=True, example="Ashram"), col("Capacity", "capacity", "number", example="100")]),
}


def category_names(session) -> list[str]:
    return [c.name for c in session.exec(select(ExpenseCategory).order_by(ExpenseCategory.id)).all() if c.active]


def blank_format() -> bytes:
    with Session(engine) as session:
        categories = category_names(session)
    book = openpyxl.Workbook()
    help_sheet = book.active
    help_sheet.title = "How to fill"
    help_sheet.append(["Sheet", "Column", "Must fill", "What to type", "Example"])
    types = {"text": "Text", "date": "Date as day-month-year", "time": "Time, 24-hour", "number": "Number only, no ₹",
             "yesno": "Yes or No"}
    for name, (_, _table, _fixed, columns) in SHEETS.items():
        sheet = book.create_sheet(name)
        sheet.append([c["heading"] for c in columns])
        sheet.freeze_panes = "A2"
        for index, column in enumerate(columns, start=1):
            letter, kind = get_column_letter(index), column["kind"]
            kind = categories if kind == "category" else kind
            sheet.cell(1, index).font = Font(bold=True)
            dimension = sheet.column_dimensions[letter]
            dimension.width = max(len(column["heading"]) + 4, 14)
            # Dates are text on purpose: a month-first Excel would turn 05-12-2026 (5 Dec) into 12 May.
            dimension.number_format = "hh:mm" if kind == "time" else "General" if kind == "number" else "@"
            allowed = kind if isinstance(kind, list) else YES_NO if kind == "yesno" else None
            if allowed and len(",".join(allowed)) <= 250:  # Excel's limit for a list typed into the rule
                choice = DataValidation(type="list", formula1=f'"{",".join(allowed)}"', allow_blank=True,
                                        showErrorMessage=True)
                choice.add(f"{letter}2:{letter}5000")
                sheet.add_data_validation(choice)
            help_sheet.append([name, column["heading"], "Yes" if column["required"] else "",
                               "One of: " + ", ".join(kind) if isinstance(kind, list) else types[kind],
                               column["example"]])
    help_sheet.append([])
    for line in ("Headings stay in row 1. Type data from row 2. Leave a sheet empty if you have nothing for it.",
                 "Dates: type day-month-year, like 05-12-2026 for 5 December. Check the date ranges before you import.",
                 "A PO that has expense lines must have an amount equal to their total."):
        help_sheet.append([line])
    for letter, width in zip("ABCDE", (18, 22, 11, 60, 34)):
        help_sheet.column_dimensions[letter].width = width
    for cell in help_sheet[1]:
        cell.font = Font(bold=True)
    for row in help_sheet.iter_rows(min_row=2, min_col=4, max_col=4):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def parse(value, kind):
    """One cell, as the type the column needs. Raises ValueError with words for the person."""
    if kind == "date":
        if isinstance(value, dt.datetime):
            return value.date()
        if isinstance(value, dt.date):
            return value
        typed = str(value).strip()
        match = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", typed)
        try:
            if match:
                day, month, year = map(int, match.groups())
                return dt.date(year, month, day)
            return dt.date.fromisoformat(typed)
        except ValueError:
            raise ValueError(f"'{typed}' is not a date. Type it like 05-12-2026") from None
    if kind == "time":
        if isinstance(value, dt.datetime):
            return value.time()
        if isinstance(value, dt.time):
            return value
        match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)(:00)?", str(value).strip())
        if not match:
            raise ValueError(f"'{value}' is not a time. Type it like 14:30")
        return dt.time(int(match[1]), int(match[2]))
    if kind == "number":
        try:
            if isinstance(value, (bool, dt.date, dt.time)):
                raise ValueError
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f"'{value}' is not a number") from None
    if kind == "yesno":
        word = "Yes" if value is True else "No" if value is False else text(value).title()
        if word not in YES_NO:
            raise ValueError("must be Yes or No")
        return word == "Yes"
    if isinstance(kind, list):
        found = next((a for a in kind if a.upper() == text(value).upper()), None)
        if not found:
            raise ValueError(f"'{value}' must be one of: {', '.join(kind)}")
        return found
    return text(value)


class Template:
    """Reads a filled blank format into the session, collecting every problem instead of stopping at the first."""

    def __init__(self, book, session):
        self.book, self.session = book, session
        self.errors: list[str] = []
        # name or number -> id; None means "listed, but its own row has an error"
        self.drivers: dict[str, int | None] = {}
        self.vehicles: dict[str, int | None] = {}
        self.places: set[str] = set()
        self.pos: dict[str, list] = {}
        self.po_lines: dict[str, float] = {}

    def run(self):
        wanted = {label(name): name for name in SHEETS}
        found = {}
        for ws in self.book.worksheets:
            key = label(ws.title)
            if key in wanted:
                found[wanted[key]] = ws
            elif key != "HOWTOFILL" and any(v not in (None, "") for row in ws.iter_rows(values_only=True) for v in row):
                self.errors.append(f"Sheet '{ws.title}' is not part of the format. Check its name.")
        for name in SHEETS:
            if name in found:
                self.read(name, found[name])
        if not self.errors:  # a bad row would make the PO totals look wrong as well
            self.check_pos()

    def read(self, name, ws):
        base, table, fixed, columns = SHEETS[name]
        rows = ws.iter_rows(values_only=True)
        known = {label(c["heading"]): c for c in columns}
        headings = {}
        for index, value in enumerate(next(rows, ())):
            if value in (None, ""):
                continue
            column = known.get(label(value))
            if not column:
                self.errors.append(f"{name}: unknown heading '{value}'.")
            elif column in headings.values():
                self.errors.append(f"{name}: heading '{value}' is there twice.")
            else:
                headings[index] = column
        bad_headings = any(e.startswith(f"{name}:") for e in self.errors)
        for number, row in enumerate(rows, start=2):
            filled = {i: v for i, v in enumerate(row) if v is not None and str(v).strip() != ""}
            if not filled or bad_headings:
                continue
            where = f"{name}, row {number}"
            stray = [get_column_letter(i + 1) for i in filled if i not in headings]
            if stray:
                self.errors.append(f"{where}: column {', '.join(stray)} has a value but no heading.")
                continue
            self.row(where, base, table, dict(fixed), columns, {headings[i]["field"]: v for i, v in filled.items()})

    def row(self, where, base, table, data, columns, values):
        problems = []
        po = None
        for column in columns:
            field, heading = column["field"], column["heading"]
            value = values.get(field)
            if value is None or (isinstance(value, str) and text(value) == ""):
                if column["required"]:
                    problems.append(f"{heading} is required")
                continue
            try:
                if field == "driver_id":
                    data[field] = self.look_up(self.drivers, text(value).upper(), value, "Drivers")
                elif field == "vehicle_id":
                    data[field] = self.look_up(self.vehicles, norm_vehicle(text(value)), value, "Vehicles")
                elif field == "po_id":
                    po = text(value).upper()
                    if len(self.pos.get(po, [])) != 1:
                        raise ValueError(f"'{value}' must match exactly one PO in Advances and POs")
                    data[field] = self.pos[po][0][0]
                else:
                    kind = category_names(self.session) if column["kind"] == "category" else column["kind"]
                    data[field] = parse(value, kind)
            except ValueError as error:
                problems.append(f"{heading}: {error}")
        if table is Expense:
            number = norm_vehicle(data.get("vehicle_no", ""))
            if number in self.vehicles:
                data["vehicle_no"] = number
        saved = None
        if not problems:
            try:
                checked = base.model_validate(data).model_dump()
            except ValidationError as error:
                titles = {c["field"]: c["heading"] for c in columns}
                problems = [f"{titles.get(e['loc'][-1], e['loc'][-1]) if e['loc'] else 'Row'}: "
                            f"{e['msg'].replace('Value error, ', '')}" for e in error.errors()]
            else:
                saved = table(**checked, **({"po_id": data.get("po_id")} if table is Expense else {}))
        duplicate = self.duplicate(table, data)
        if duplicate:
            problems.append(duplicate)
            saved = None
        if saved and not problems:
            if table is Expense and not saved.department and self.vehicles.get(norm_vehicle(saved.vehicle_no)):
                vehicle = self.session.get(Vehicle, self.vehicles[norm_vehicle(saved.vehicle_no)])
                saved.department = vehicle.department if vehicle else ""  # the vehicle's department
            if table in (Expense, ActionPlan, Vehicle) and saved.department:  # a new department joins the master
                saved.department = contacts.add_department(self.session, saved.department)
            self.session.add(saved)
            self.session.flush()
        self.remember(table, data, saved.id if saved and not problems else None)
        if po and saved:
            self.po_lines[po] = self.po_lines.get(po, 0) + saved.amount
        self.errors.extend(f"{where}: {p}." for p in problems)

    @staticmethod
    def look_up(known, key, typed, sheet):
        if key not in known:
            raise ValueError(f"'{typed}' is not in the {sheet} sheet")
        return known[key]

    def duplicate(self, table, data):
        if table is Driver and text(data.get("name")).upper() in self.drivers:
            return f"Name: '{data['name']}' is listed twice"
        if table is Vehicle and norm_vehicle(data.get("vehicle_no", "")) in self.vehicles:
            return f"Vehicle no.: '{data['vehicle_no']}' is listed twice"
        if table is StayLocation and text(data.get("name")).upper() in self.places:
            return f"Location: '{data['name']}' is listed twice"
        return None

    def remember(self, table, data, new_id):
        if table is Driver and data.get("name"):
            self.drivers.setdefault(text(data["name"]).upper(), new_id)
        elif table is Vehicle and norm_vehicle(data.get("vehicle_no", "")):
            self.vehicles.setdefault(norm_vehicle(data["vehicle_no"]), new_id)
        elif table is StayLocation and data.get("name"):
            self.places.add(text(data["name"]).upper())
        elif table is MoneyEntry and data.get("kind") == "PO" and data.get("po_no"):
            self.pos.setdefault(data["po_no"].upper(), []).append((new_id, data.get("amount")))

    def check_pos(self):
        for po, total in self.po_lines.items():
            amount = self.pos[po][0][1]
            if round(total - amount, 2):
                self.errors.append(f"PO {po}: its amount is {amount:,.2f} but its expense lines add up to {total:,.2f}.")


def summary(session):
    """What the file holds. Date ranges are shown so that swapped day and month can be spotted."""
    every = lambda table: session.exec(select(table)).all()
    trips, entries = every(GuestTrip), every(MoneyEntry)
    lists = [
        ("Drivers", every(Driver), None), ("Vehicles", every(Vehicle), None),
        ("Arrivals", [t for t in trips if t.direction == "Arrival"], "date"),
        ("Departures", [t for t in trips if t.direction == "Departure"], "date"),
        ("Advances", [e for e in entries if e.kind == "Advance"], "date"),
        ("POs", [e for e in entries if e.kind == "PO"], "date"),
        ("Expenses", every(Expense), "date"), ("Departments", every(ActionPlan), "from_date"),
        ("Stay locations", every(StayLocation), None),
    ]
    out = []
    for name, rows, field in lists:
        days = sorted(d for d in (getattr(r, field) for r in rows) if d) if field else []
        out.append({"name": name, "rows": len(rows),
                    "first": days[0].isoformat() if days else None, "last": days[-1].isoformat() if days else None})
    return out


def run_import(data: bytes, filename: str, who: str, save: bool) -> dict:
    """Checks the file and, if asked and there is no error, saves all of it. Otherwise nothing is saved."""
    try:
        book = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    except Exception:
        raise ImportStop("This is not an Excel (.xlsx) file, or it is damaged.") from None
    titles = {label(t) for t in book.sheetnames}
    old = "VEHICLEMASTER" in titles
    if not old and not titles & {label(name) for name in SHEETS}:
        raise ImportStop("This file is neither the blank format nor the old workbook.")
    # The lock and the check inside it stop two people importing the same data twice.
    with money.lock, Session(engine) as session:
        if has_data(session):
            raise ImportStop(NOT_EMPTY)
        session.info["no_history"] = True  # one history line for the whole import
        errors, notes = [], []
        try:
            reader = Importer(book, session) if old else Template(book, session)
            reader.run()
            errors, notes = ([], reader.notes) if old else (reader.errors, [])
        except ImportStop as stop:
            errors = [str(stop)]
            session.rollback()
        lists = summary(session)
        balance = money.balance(session)
        if not errors and not any(x["rows"] for x in lists):
            errors = ["The file has no data."]
        if balance["balance"] < 0 and not errors:
            notes.append(f"The balance in hand will be below zero ({balance['balance']:,.2f}).")
        saved = save and not errors
        if saved:
            history.record(session.connection(), who, "Imported", "Workbook", 0, filename[:100], "First import")
            session.commit()
        return {"saved": saved, "format": "Old workbook" if old else "Blank format", "errors": errors[:200],
                "more_errors": max(len(errors) - 200, 0), "notes": notes, "lists": lists, "money": balance}


router = APIRouter(prefix="/api/import")


@router.get("/status")
def status():
    with Session(engine) as session:
        return {"empty": not has_data(session)}


@router.get("/format.xlsx")
def download_format():
    return Response(blank_format(), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="STH blank format.xlsx"'})


@router.post("")
async def upload(request: Request, name: str = "file.xlsx", save: bool = False):
    # This content type cannot be sent by a page from another website, so only our screens can import.
    if request.headers.get("content-type") != XLSX:
        raise HTTPException(415, "Choose an Excel (.xlsx) file.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "The file is larger than 5 MB.")
    who = request.client.host if request.client else ""
    try:
        return await run_in_threadpool(run_import, bytes(data), name, who, save)
    except ImportStop as stop:
        raise HTTPException(409 if str(stop) == NOT_EMPTY else 400, str(stop)) from None
