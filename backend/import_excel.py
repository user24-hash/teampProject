"""One-time import:  python import_excel.py "path/to/STH Program 2026-27.xlsx" [--reset]"""
import argparse
import datetime as dt
import re
import sys
from pathlib import Path

import openpyxl
from sqlmodel import Session, SQLModel, select

import history
import contacts
from corrections import VEHICLES, fix_guest_names, fix_person
from db import backup, engine, init_db
from models import (TABLES, ActionPlan, Driver, Expense, GuestTrip, MoneyEntry, StayLocation, Vehicle,
                    norm_vehicle)

CATEGORY_BY_TEXT = {
    "DIESEL": "Diesel", "PETROL": "Petrol", "CNG": "CNG", "REPAIR & MAINT": "Repair & Maint",
    "GEN & MAINT": "Gen & Maint", "PUNCTURE": "Puncture", "CAR WASHING": "Car Washing",
    "PARKING": "Parking", "TRAVELLING TKT": "Travelling Tkt", "DRIVER SALARY": "Driver Salary",
}


class ImportStop(Exception):
    pass


def text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    out = " ".join(str(value).split())
    return "" if out in ("-", "–") else out


def number(value):
    return float(value) if isinstance(value, (int, float)) else None


def as_date(value):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    match = re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})", text(value))
    if not match:
        return None
    day, month, year = map(int, match.groups())
    return dt.date(year + 2000 if year < 100 else year, month, day)


def date_range(value):
    """A date cell, or text like "25-12-2026 To 30-12-26"."""
    parts = re.findall(r"\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}", str(value)) if isinstance(value, str) else []
    if len(parts) == 2:
        return as_date(parts[0]), as_date(parts[1])
    return as_date(value), None


def as_time(value):
    if isinstance(value, dt.datetime):
        return value.time()
    return value if isinstance(value, dt.time) else None


def sheet(book, name):
    for title in book.sheetnames:
        if title.strip().upper() == name.upper():
            return book[title]
    raise ImportStop(f"Sheet '{name}' is missing from the workbook.")


def rows_of(ws):
    """Each row as {column number: value}, with its Excel row number."""
    for index, row in enumerate(ws.iter_rows(values_only=True), start=1):
        yield index, {col: v for col, v in enumerate(row, start=1) if v not in (None, "")}


def label(value) -> str:
    return re.sub(r"[^A-Z0-9]", "", text(value).upper())


MASTERS = ("expense_category", "department")  # lists, not data: an import adds to them and a reset keeps them


def has_data(session) -> bool:
    return any(session.exec(select(t)).first() for _, t, _date in TABLES.values() if t.__tablename__ not in MASTERS)


class Importer:
    def __init__(self, book, session):
        self.book, self.session = book, session
        self.drivers: dict[str, Driver] = {}
        self.vehicles: dict[str, Vehicle] = {}
        self.notes: list[str] = []

    def add(self, row):
        self.session.add(row)
        self.session.flush()
        return row

    def driver(self, name, phone="", **extra):
        name = fix_person(text(name))
        if not name:
            return None
        found = self.drivers.get(name.upper())
        if not found:
            found = self.drivers[name.upper()] = self.add(Driver(name=name, phone=phone))
        found.phone = found.phone or phone
        for field, value in extra.items():
            setattr(found, field, value)
        self.session.add(found)
        return found

    def match_vehicle(self, typed: str):
        """Returns (number to store, vehicle or None)."""
        raw = norm_vehicle(typed)
        if not raw or not any(c.isdigit() for c in raw):
            return typed.upper(), None
        raw = VEHICLES.get(raw, raw)
        if raw in self.vehicles:
            return raw, self.vehicles[raw]
        if raw.isdigit() and len(raw) == 4:
            hits = [v for no, v in self.vehicles.items() if no.endswith(raw)]
            if len(hits) == 1:
                return hits[0].vehicle_no, hits[0]
        # A corrected number is kept even when it is not in the master (a volunteer's own vehicle).
        return (raw if norm_vehicle(typed) in VEHICLES else typed.upper()), None

    # ---------- sheets ----------

    def vehicle_master(self):
        ws = sheet(self.book, "VEHICLE MASTER")
        driver_block = False
        for _, row in rows_of(ws):
            if label(row.get(5)) == "REGULARDRIVERNAME":
                driver_block = True
                continue
            if driver_block:
                self.driver(row.get(5), text(row.get(6)))
                self.driver(row.get(8), text(row.get(9)), kind="New")
                continue
            # (type, number, model, from whom, driver, contact) columns for the 4W and 2W blocks
            for wheels, cols in (("4W", (3, 4, 5, 6, 7, 8)), ("2W", (12, 13, 14, 15, None, None))):
                kind, no, model, given, drv, contact = (row.get(c) if c else None for c in cols)
                if not label(kind).endswith("WH") or not text(no):
                    continue
                no = norm_vehicle(text(no))
                if no in self.vehicles:
                    self.notes.append(f"Vehicle {no} is listed twice; kept once.")
                    continue
                driver = self.driver(drv, text(contact))
                self.vehicles[no] = self.add(Vehicle(
                    wheels=wheels, vehicle_no=no, model=text(model), from_whom=text(given),
                    driver_id=driver.id if driver else None))

    def driver_salaries(self):
        for _, row in rows_of(sheet(self.book, "New Driver Sal Details")):
            name = text(row.get(3))
            if not name or label(name) == "NAME":
                continue
            basis = "Day" if "PER DAY" in name.upper() else "Month"
            name = re.sub(r"\(\s*PER DAY\s*\)", "", name, flags=re.I).strip()
            self.driver(name, text(row.get(4)), kind="New", joined_on=as_date(row.get(5)),
                        salary=number(row.get(6)), pay_basis=basis, remarks=text(row.get(7)))

    def guests(self, sheet_name, direction):
        columns = None
        for index, row in rows_of(sheet(self.book, sheet_name)):
            if columns is None:
                names = {label(v): c for c, v in row.items()}
                if "GUESTNAME" in names:
                    columns = names
                continue

            def cell(*headers):
                return next((row.get(columns[h]) for h in headers if h in columns), None)

            guest = fix_guest_names(", ".join(
                p.strip(" ,") for p in str(cell("GUESTNAME") or "").split("\n") if p.strip(" ,")))
            if not text(guest):
                continue
            remarks = [text(cell("REMARKS"))]
            vehicle_text = text(cell("VEHICLENO"))
            _, vehicle = self.match_vehicle(vehicle_text)
            if vehicle_text and not vehicle:
                remarks.append(f"Car in sheet: {vehicle_text}")
                self.notes.append(f"{sheet_name} row {index}: car {vehicle_text} is not in Vehicle Master.")
            driver = self.driver(cell("DRIVERNAME"), text(cell("CONTACNO", "CONTACTNO")))
            status = text(cell("STATUS")).title()
            count = number(cell("NOOFGUEST"))
            self.add(GuestTrip(
                direction=direction,
                date=as_date(cell("ARRIVALDATE" if direction == "Arrival" else "DEPARTUREDATE")),
                time=as_time(cell("TIME", "DEPARTURETIME")),
                mode=text(cell("MODE")), guest_name=text(guest),
                guest_count=int(count) if count is not None else 1,
                from_place=text(cell("COMINGFROM", "DEAPARTUREFROM", "DEPARTUREFROM")),
                to_place=text(cell("ARRIVAL")),
                needs_car=text(cell("REQUIREDCAR")).upper() != "NO",
                vehicle_id=vehicle.id if vehicle else None, driver_id=driver.id if driver else None,
                status=status if status in ("Done", "Cancelled") else "Pending",
                remarks="; ".join(r for r in remarks if r)))

    def advances(self):
        for _, row in rows_of(sheet(self.book, "ADVANCE DETAILS")):
            for kind, date_col, amount_col in (("Advance", 3, 4), ("PO", 6, 7)):
                day, amount = as_date(row.get(date_col)), number(row.get(amount_col))
                if day and amount:
                    self.add(MoneyEntry(date=day, kind=kind, amount=amount))

    def expenses(self):
        """The sheet holds several blocks, each with its own header row and columns."""
        blocks, layout = [], None
        for index, row in rows_of(sheet(self.book, "EXPENSES SHEET")):
            if label(row.get(2)) == "SRNO":
                first = label(row.get(5)) == "VEHICLE"
                layout = (dict(wheels=5, category=6, no=7, qty=8, amount=9, paid=10, phone=11, part=12,
                               remark=13, extra=14) if first else
                          dict(wheels=None, category=5, no=6, qty=7, amount=8, paid=9, phone=10, part=None,
                               remark=11, extra=14))
                blocks.append({"lines": [], "po_note": False})
                continue
            if not blocks:
                continue
            if any("PO SUBMITTED" in str(v).upper() for v in row.values()):
                blocks[-1]["po_note"] = True
            day, amount = as_date(row.get(4)), number(row.get(layout["amount"]))
            if not day or amount is None:
                continue
            get = lambda k: text(row.get(layout[k])) if layout[k] else ""
            category = CATEGORY_BY_TEXT.get(get("category").upper())
            if not category:
                category = "Other"
                self.notes.append(f"Expenses row {index}: unknown category '{get('category')}', saved as Other.")
            no, vehicle = self.match_vehicle(get("no"))
            wheels = {"2WH": "2W", "4WH": "4W"}.get(get("wheels").upper(), vehicle.wheels if vehicle else "")
            particulars = get("part")  # Expenses no longer has a Particulars field: it is kept in the remarks
            if no and not any(c.isdigit() for c in no):
                # "ENGINE SWITCH" or "JALNA-CSN" was typed in the number column
                particulars, no = " - ".join(p for p in (particulars, no) if p), ""
            remarks = [particulars, get("remark"), get("extra") if "PO SUBMITTED" not in get("extra").upper() else ""]
            blocks[-1]["lines"].append(self.add(Expense(
                date=day, category=category, wheels=wheels, vehicle_no=no,
                qty=number(row.get(layout["qty"])) or None, amount=amount,
                paid_to=fix_person(get("paid")), phone=get("phone"),
                remarks="; ".join(r for r in remarks if r))))
            if no and not vehicle:
                self.notes.append(f"Expenses row {index}: vehicle {no} is not in Vehicle Master.")
        self.link_pos(blocks)

    def link_pos(self, blocks):
        """The "PO SUBMITTED" notes give an amount but no number, so match them to the PO list by amount."""
        number_ = 0
        for block in blocks:
            if not block["po_note"]:
                continue
            total = round(sum(x.amount for x in block["lines"]), 2)
            po = self.session.exec(select(MoneyEntry).where(
                MoneyEntry.kind == "PO", MoneyEntry.amount == total, MoneyEntry.po_no == "")).first()
            if not po:
                raise ImportStop(f"A block marked 'PO SUBMITTED' adds up to {total:g}, but ADVANCE DETAILS has "
                                 "no PO of that amount. Nothing was imported.")
            number_ += 1
            po.po_no = f"IMPORT-{number_}"
            po.note = "Linked to the expense lines during import"
            self.session.add(po)
            for line in block["lines"]:
                line.po_id = po.id
                self.session.add(line)
            self.session.flush()

    def action_plan(self):
        location_block = False
        for _, row in rows_of(sheet(self.book, "ACTION PLAN")):
            if label(row.get(15)) == "LOCATION":
                location_block = True
            elif location_block and text(row.get(15)) and number(row.get(16)) is not None:
                self.add(StayLocation(name=text(row.get(15)), capacity=int(row[16])))
            department = text(row.get(3))
            if not department or label(department) == "PARTICULARS" or number(row.get(2)) is None:
                continue
            start, end = date_range(row.get(7))
            self.add(ActionPlan(
                department=contacts.add_department(self.session, department), responsible_person=text(row.get(4)), phone=text(row.get(5)),
                strength=int(number(row.get(6)) or 0), from_date=start, to_date=end,
                from_location=text(row.get(8)), pick_time=as_time(row.get(9)),
                two_wh=int(number(row.get(10)) or 0), four_wh=int(number(row.get(11)) or 0),
                bus=int(number(row.get(12)) or 0)))

    def run(self):
        for name, read in (
            ("VEHICLE MASTER", self.vehicle_master), ("New Driver Sal Details", self.driver_salaries),
            ("GUEST ARRIVAL", lambda: self.guests("GUEST ARRIVAL", "Arrival")),
            ("GUEST DEPARTURE", lambda: self.guests("GUEST DEPARTURE", "Departure")),
            ("ADVANCE DETAILS", self.advances), ("EXPENSES SHEET", self.expenses), ("ACTION PLAN", self.action_plan),
        ):
            try:
                read()
            except ImportStop:
                raise
            except Exception as error:
                reason = str(getattr(error, "orig", error)).splitlines()[0]
                raise ImportStop(f"Could not read sheet '{name}': {reason}. Nothing was imported.") from error


def import_workbook(path, reset=False):
    """All or nothing: the old data is replaced only if the whole import succeeds."""
    book = openpyxl.load_workbook(path, data_only=True)
    init_db()
    with Session(engine) as session:
        if has_data(session):
            if not reset:
                raise ImportStop("The database already has data. Use --reset to replace it.")
            backup(f"before-reset-{dt.datetime.now():%Y-%m-%d-%H%M%S}")
            for t in reversed(SQLModel.metadata.sorted_tables):
                if t.name not in ("audit_log", *MASTERS):
                    session.exec(t.delete())
        session.info["no_history"] = True  # one line for the whole import, not one per row
        importer = Importer(book, session)
        importer.run()
        history.record(session.connection(), "this computer", "Imported", "Workbook", 0, Path(path).name,
                       "Earlier data was replaced" if reset else "First import")
        session.commit()
        return importer.notes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workbook")
    parser.add_argument("--reset", action="store_true", help="delete current data first")
    args = parser.parse_args()
    try:
        notes = import_workbook(args.workbook, args.reset)
    except ImportStop as stop:
        sys.exit(str(stop))
    import money

    with Session(engine) as session:
        for name, (_, t, _date) in TABLES.items():
            print(f"{name:15} {len(session.exec(select(t)).all())} rows")
        for k, v in money.balance(session).items():
            print(f"{k:15} {v:,.2f}")
    print(f"\n{len(notes)} things to check:")
    for note in notes:
        print(" -", note)


if __name__ == "__main__":
    main()
