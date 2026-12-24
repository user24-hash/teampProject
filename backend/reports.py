"""Summary, checks and reports. Every report is a title plus tables of columns, rows and a total row."""
import datetime as dt
from types import SimpleNamespace
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select

import export_xlsx
import money
from corrections import PERSONAL
from db import get_session
from models import (ATTENDANCE, FUEL, ExpenseCategory, ActionPlan, Attendance, DemoSession, Driver, Expense, GuestTrip, MoneyEntry,
                    StayLocation, Vehicle, VehicleUse, advance_label, norm_vehicle)
import fuel

router = APIRouter(prefix="/api", tags=["reports"])


class Data:
    """Everything loaded once. Fine for a few thousand rows."""

    def __init__(self, session: Session, start=None, end=None):
        load = lambda t: session.exec(select(t).order_by(t.id)).all()
        self.start, self.end = start, end
        self.vehicles = load(Vehicle)
        self.drivers = load(Driver)
        self.trips = load(GuestTrip)
        self.demos = load(DemoSession)
        found = load(ExpenseCategory)
        self.categories = [c.name for c in found]
        self.units = {c.name: c.unit for c in found if c.unit}
        self.expenses = load(Expense)
        self.entries = load(MoneyEntry)
        self.plans = load(ActionPlan)
        self.locations = load(StayLocation)
        self.attendance = load(Attendance)
        self.register = load(VehicleUse)
        self.vehicle_by_id = {v.id: v for v in self.vehicles}
        self.entry_by_id = {e.id: e for e in self.entries}
        self.driver_by_id = {d.id: d for d in self.drivers}
        self.vehicle_by_no = {norm_vehicle(v.vehicle_no): v for v in self.vehicles}
        self.balance = money.balance(session)
        self.po_lines = defaultdict(list)
        for x in self.expenses:
            self.po_lines[x.po_id].append(x)

    def within(self, rows):
        if not (self.start or self.end):
            return list(rows)
        return [r for r in rows if r.date and (not self.start or r.date >= self.start)
                and (not self.end or r.date <= self.end)]

    def vehicle_no(self, trip):
        v = self.vehicle_by_id.get(trip.vehicle_id)
        return v.vehicle_no if v else ""

    def driver_name(self, driver_id):
        d = self.driver_by_id.get(driver_id)
        return d.name if d else ""

    def lines_of(self, po_id):
        return self.po_lines.get(po_id, [])


def table(title, columns, rows, total=None):
    return {"title": title, "columns": columns, "rows": rows, "total": total}


def r2(value):
    return round(value, 2)


def total_of(rows, columns, label="Total"):
    """Total row: the label, sums for the given column numbers, blanks elsewhere."""
    if not rows:
        return None
    out = [""] * len(rows[0])
    out[0] = label
    for i in columns:
        out[i] = r2(sum(row[i] or 0 for row in rows if row[i] != ""))
    return out


def nice(day):
    return day.strftime("%d-%m-%Y")


def key(text):
    return " ".join((text or "").upper().split())


# ---------- money ----------

def spend_by_day(d: Data):
    """{date: {category: amount}}. POs with no expense lines count on the PO date."""
    days = defaultdict(lambda: defaultdict(float))
    for x in d.expenses:
        days[x.date][x.category] += x.amount
    for e in d.entries:
        if e.kind == "PO" and not d.lines_of(e.id):
            days[e.date]["PO without detail"] += e.amount
    return days


def money_by_day(d: Data):
    days = spend_by_day(d)
    advances = defaultdict(float)
    for e in d.entries:
        if e.kind == "Advance":
            advances[e.date] += e.amount
    pos = defaultdict(float)
    for e in d.entries:
        if e.kind == "PO":
            pos[e.date] += e.amount
    cats = [c for c in d.categories + ["PO without detail"] if any(c in v for v in days.values())]
    rows, running = [], 0.0
    for day in sorted(set(days) | set(advances) | set(pos)):
        opening = running
        spent = sum(days[day].values()) if day in days else 0
        running = opening + advances.get(day, 0) - pos.get(day, 0)  # the balance moves with POs, not spending
        if (d.start and day < d.start) or (d.end and day > d.end):
            continue
        rows.append([day.isoformat(), r2(opening), r2(advances.get(day, 0))]
                    + [r2(days[day].get(c, 0)) if day in days else 0 for c in cats]
                    + [r2(spent), r2(pos.get(day, 0)), r2(running)])
    total = total_of(rows, range(2, 3 + len(cats) + 2))
    columns = ["Date", "Opening balance", "Advance"] + cats + ["Spent", "PO", "Closing balance"]
    return [table("Money by day", columns, rows, total)]


def advances_and_pos(d: Data):
    entries = sorted(d.within(d.entries), key=lambda e: e.date)
    adv = [[e.date.isoformat(), e.amount, e.note] for e in entries if e.kind == "Advance"]
    pos = [[e.date.isoformat(), e.po_no, e.amount, len(d.lines_of(e.id)), e.note]
           for e in entries if e.kind == "PO"]
    return [table("Advances", ["Date", "Amount", "Note"], adv, total_of(adv, [1])),
            table("POs", ["Date", "PO no.", "Amount", "Expense lines", "Note"], pos, total_of(pos, [2, 3]))]


EXPENSE_COLUMNS = ["Date", "Header", "Vehicle no.", "Quantity", "Amount", "Paid to", "Contact",
                   "Remarks", "Paid from", "Bill date", "Department"]


def paid_from(d: Data, x):
    if x.from_store:
        return "To collect from Store"
    e = d.entry_by_id.get(x.advance_id)
    return advance_label(e.date, e.amount, e.note) if e else "Not set"


def expense_row(d: Data, x):
    return [x.date.isoformat(), x.category, x.vehicle_no, x.qty or "", x.amount, x.paid_to,
            x.phone, x.remarks, paid_from(d, x), x.bill_date.isoformat() if x.bill_date else "", x.department]


def advance_totals(d: Data):
    """(entry, number of expenses, used, left) for every advance, oldest first."""
    out = []
    for e in sorted((e for e in d.entries if e.kind == "Advance"), key=lambda e: (e.date, e.id)):
        lines = [x for x in d.expenses if x.advance_id == e.id]
        used = r2(sum(x.amount for x in lines))
        out.append((e, len(lines), used, r2(e.amount - used)))
    return out


def advance_use(d: Data):
    # Used and left always count every expense, whatever dates are chosen; the dates pick the lines listed.
    rows = [[e.date.isoformat(), e.note, e.amount, count, used, left] for e, count, used, left in advance_totals(d)]
    lines = sorted(d.within(d.expenses), key=lambda x: x.date)
    store = [expense_row(d, x) for x in lines if x.from_store]
    unset = [expense_row(d, x) for x in lines if not x.from_store and not x.advance_id]
    return [table("Advance use", ["Date", "Note", "Amount", "Expenses", "Used", "Left"], rows,
                  total_of(rows, [2, 3, 4, 5])),
            table("To collect from Store", EXPENSE_COLUMNS, store, total_of(store, [4])),
            table("Paid from not set", EXPENSE_COLUMNS, unset, total_of(unset, [4]))]


def po_not_generated(d: Data):
    rows = [expense_row(d, x) for x in sorted(d.within(d.expenses), key=lambda x: x.date) if x.po_id is None]
    return [table("PO not generated", EXPENSE_COLUMNS, rows, total_of(rows, [4]))]


def quantity(d: Data, lines, unit):
    return r2(sum(x.qty or 0 for x in lines if d.units.get(x.category) == unit))


def expenses_report(d: Data):
    lines = sorted(d.within(d.expenses), key=lambda x: x.date)
    rows = [expense_row(d, x) for x in lines]
    cats = [c for c in d.categories if any(x.category == c for x in lines)]
    by_day = []
    for day in sorted({x.date for x in lines}):
        of_day = [x for x in lines if x.date == day]
        by_day.append([day.isoformat()]
                      + [r2(sum(x.amount for x in of_day if x.category == c)) for c in cats]
                      + [r2(sum(x.amount for x in of_day)), quantity(d, of_day, "L"), quantity(d, of_day, "kg")])
    return [table("All expenses", EXPENSE_COLUMNS, rows, total_of(rows, [4])),
            table("By day and header", ["Date"] + cats + ["Total", "Quantity (L)", "Quantity (kg)"], by_day,
                  total_of(by_day, range(1, len(cats) + 4)))]


def _vehicle_groups(d: Data):
    groups = defaultdict(list)
    for x in d.within(d.expenses):
        groups[norm_vehicle(x.vehicle_no)].append(x)
    return groups


def _vehicle_money(lines):
    def total(cat, field):
        return r2(sum(getattr(x, field) or 0 for x in lines if x.category == cat))

    cells = []
    for fuel in FUEL:
        cells += [total(fuel, "qty"), total(fuel, "amount")]
    return cells + [total("Repair & Maint", "amount"), r2(sum(x.amount for x in lines)), len(lines)]


FUEL_COLUMNS = ["Diesel (L)", "Diesel ₹", "Petrol (L)", "Petrol ₹", "CNG (kg)", "CNG ₹",
                "Repair ₹", "Total ₹", "Entries"]


def fuel_by_vehicle(d: Data):
    rows = []
    for no, lines in _vehicle_groups(d).items():
        v = d.vehicle_by_no.get(no)
        label = v.vehicle_no if v else (lines[0].vehicle_no if no else "No vehicle")
        rows.append([label, v.model if v else "", (v.rider_name or d.driver_name(v.driver_id)) if v else ""]
                    + _vehicle_money(lines))
    rows.sort(key=lambda r: -r[-2])
    return [table("Fuel and vehicle-wise", ["Vehicle no.", "Model", "Driver"] + FUEL_COLUMNS, rows,
                  total_of(rows, range(3, 12)))]


def spend_by_person(d: Data):
    groups = defaultdict(list)
    for x in d.within(d.expenses):
        groups[key(x.paid_to)].append(x)
    rows = [[lines[0].paid_to or "(not entered)", next((x.phone for x in lines if x.phone), ""),
             len(lines), r2(sum(x.amount for x in lines))] for lines in groups.values()]
    rows.sort(key=lambda r: -r[3])
    return [table("Spend by person", ["Paid to", "Contact", "Entries", "Amount"], rows, total_of(rows, [2, 3]))]


def spend_by_department(d: Data):
    groups = defaultdict(list)
    for x in d.within(d.expenses):
        groups[key(x.department)].append(x)
    rows, detail = [], []
    # POs entered without expense lines are spending too (they count in Total spent) but have no department
    bare = [e for e in d.within(d.entries) if e.kind == "PO" and not d.lines_of(e.id)]
    if bare:
        groups["(PO WITHOUT EXPENSE LINES)"] = [SimpleNamespace(department="(PO without expense lines)", category="(PO total)",
                                                                amount=e.amount) for e in bare]
    for lines in sorted(groups.values(), key=lambda lines: -sum(x.amount for x in lines)):
        name = lines[0].department or "(not entered)"
        rows.append([name, len(lines), r2(sum(x.amount for x in lines))])
        by_header = defaultdict(list)
        for x in lines:
            by_header[x.category].append(x)
        detail += sorted(([name, header, len(xs), r2(sum(x.amount for x in xs))] for header, xs in by_header.items()),
                         key=lambda r: -r[3])
    return [table("Spend by department", ["Department", "Entries", "Amount"], rows, total_of(rows, [1, 2])),
            table("Department and header", ["Department", "Header", "Entries", "Amount"], detail,
                  total_of(detail, [2, 3]))]


def personal_vehicles(d: Data):
    rows = []
    for no, lines in _vehicle_groups(d).items():
        if no in d.vehicle_by_no:
            continue
        note = PERSONAL.get(no, "Not in Vehicle Master" if no else "No vehicle")
        rows.append([lines[0].vehicle_no or "No vehicle", note, len(lines),
                     quantity(d, lines, "L"), quantity(d, lines, "kg"),
                     r2(sum(x.amount for x in lines)),
                     ", ".join(sorted({x.paid_to for x in lines if x.paid_to}))])
    rows.sort(key=lambda r: -r[5])
    return [table("Personal and unknown vehicles",
                  ["Vehicle no.", "Type", "Entries", "Quantity (L)", "Quantity (kg)", "Amount", "Paid to"],
                  rows, total_of(rows, [2, 3, 4, 5]))]


# ---------- vehicles, drivers, guests, teams ----------

def vehicle_master(d: Data):
    groups = _vehicle_groups(d)
    rows = []
    for v in d.vehicles:
        lines = groups.get(norm_vehicle(v.vehicle_no), [])
        trips = sum(1 for t in d.within(d.trips) if t.vehicle_id == v.id)
        rows.append([v.wheels, v.vehicle_no, v.model, v.from_whom, v.rider_name or d.driver_name(v.driver_id), trips,
                     r2(sum(x.amount for x in lines))])
    counts = defaultdict(int)
    for v in d.vehicles:
        counts[(v.wheels, key(v.model))] += 1
    by_model = [[w, m or "(no model)", n] for (w, m), n in sorted(counts.items())]
    return [table("Vehicles", ["Type", "Vehicle no.", "Model", "From whom", "Driver", "Guest trips", "Spend"],
                  rows, total_of(rows, [5, 6])),
            table("Count by model", ["Type", "Model", "Vehicles"], by_model, total_of(by_model, [2]))]


def drivers_report(d: Data):
    rows = []
    for drv in d.drivers:
        paid = sum(x.amount for x in d.within(d.expenses)
                   if x.category == "Driver Salary" and key(x.paid_to) == key(drv.name))
        vehicles = ", ".join(v.vehicle_no for v in d.vehicles if v.driver_id == drv.id)
        rows.append([drv.name, drv.phone, drv.kind, drv.joined_on.isoformat() if drv.joined_on else "",
                     drv.salary if drv.salary is not None else "", drv.pay_basis, vehicles, r2(paid), drv.remarks])
    return [table("Drivers", ["Name", "Contact", "Kind", "Joined", "Salary", "Per", "Vehicle",
                              "Paid so far", "Remarks"], rows, total_of(rows, [7]))]


def attendance_report(d: Data):
    marks = d.within(d.attendance)
    rows = []
    for drv in d.drivers:
        own = [a.status for a in marks if a.driver_id == drv.id]
        if not own and not drv.active:
            continue
        counts = [own.count(status) for status in ATTENDANCE]
        rows.append([drv.name, *counts, counts[0] + counts[1] / 2])
    by_day = []
    for day in sorted({a.date for a in marks}):
        own = [a.status for a in marks if a.date == day]
        by_day.append([day.isoformat(), *[own.count(status) for status in ATTENDANCE]])
    return [table("Attendance by driver", ["Driver", *ATTENDANCE, "Days worked"], rows, total_of(rows, range(1, 6))),
            table("Attendance by day", ["Date", *ATTENDANCE], by_day, total_of(by_day, range(1, 5)))]


def _trip_when(t):
    return (t.date or dt.date.max, t.time or dt.time.max)


def guests_report(d: Data):
    tables = []
    for direction in ("Arrival", "Departure"):
        trips = sorted((t for t in d.within(d.trips) if t.direction == direction), key=_trip_when)
        rows = [[t.date.isoformat() if t.date else "Awaited", t.time.strftime("%I:%M %p") if t.time else "",
                 t.mode, t.guest_name, t.guest_count, t.from_place, t.to_place, d.vehicle_no(t),
                 d.driver_name(t.driver_id), t.status, t.remarks] for t in trips]
        tables.append(table(direction + "s", ["Date", "Time", "Mode", "Guest", "Guests", "From", "To",
                                             "Car", "Driver", "Status", "Remarks"], rows, total_of(rows, [4])))
    return tables


def _vehicle_need(d: Data):
    have2 = sum(1 for v in d.vehicles if v.wheels == "2W")
    have4 = sum(1 for v in d.vehicles if v.wheels == "4W")
    return [["2 Wheelers", sum(p.two_wh for p in d.plans), have2],
            ["4 Wheelers", sum(p.four_wh for p in d.plans), have4]]


def _capacity(d: Data):
    rows = []
    for loc in d.locations:
        teams = [p for p in d.plans if key(p.from_location) == key(loc.name)]
        people = sum(p.strength for p in teams)
        rows.append([loc.name, loc.capacity, people, loc.capacity - people,
                     ", ".join(f"{p.department} ({p.strength})" for p in teams)])
    return rows


def teams_report(d: Data):
    teams = [[p.department, p.responsible_person, p.phone, p.strength,
              p.from_date.isoformat() if p.from_date else "", p.to_date.isoformat() if p.to_date else "",
              p.from_location, p.pick_time.strftime("%I:%M %p") if p.pick_time else "",
              p.two_wh, p.four_wh, p.bus] for p in d.plans]
    need = [[name, needed, have, have - needed] for name, needed, have in _vehicle_need(d)]
    need.append(["Buses", sum(p.bus for p in d.plans), "Arrange separately", ""])
    capacity = _capacity(d)
    return [table("Teams", ["Department", "Responsible", "Contact", "Strength", "From", "To", "Location",
                            "Pick time", "2W", "4W", "Bus"], teams, total_of(teams, [3, 8, 9, 10])),
            table("Vehicles needed and available", ["Type", "Needed", "Available", "Spare"], need),
            table("Location capacity", ["Location", "Capacity", "People", "Space left", "Teams"], capacity,
                  total_of(capacity, [1, 2, 3]))]


def daily_needs(d: Data):
    today = dt.date.today()
    dates = [t.date for t in d.trips if t.date] + [p.from_date for p in d.plans if p.from_date]
    last = max(dates, default=today)
    rows = []
    day = max(today, d.start) if d.start else today
    # At most a year, so one mistyped year cannot flood or break the report.
    for _ in range(min((min(last, d.end or last) - day).days + 1, 366)):
        trips = [t for t in d.trips if t.date == day and t.status != "Cancelled"]
        arr = [t for t in trips if t.direction == "Arrival"]
        dep = [t for t in trips if t.direction == "Departure"]
        on_site = [p for p in d.plans if p.from_date and p.from_date <= day and (not p.to_date or day <= p.to_date)]
        no_car = sum(1 for t in trips if t.status == "Pending" and t.needs_car and not t.vehicle_id)
        rows.append([day.isoformat(), len(arr), sum(t.guest_count for t in arr), len(dep),
                     sum(t.guest_count for t in dep), no_car, sum(p.strength for p in on_site),
                     sum(p.two_wh for p in on_site), sum(p.four_wh for p in on_site), sum(p.bus for p in on_site)])
        if day < dt.date.max:
            day += dt.timedelta(days=1)
    return [table("Daily needs", ["Date", "Arrivals", "Guests arriving", "Departures", "Guests leaving",
                                  "Trips with no car", "Team members", "2W needed", "4W needed", "Buses"], rows)]


def checks(d: Data):
    """(level, area, what). Level is Urgent or Check."""
    found = []
    for t in sorted(d.trips, key=_trip_when):
        if t.status == "Pending" and t.needs_car and not t.vehicle_id:
            when = nice(t.date) if t.date else "date awaited"
            found.append(["Urgent", "Guests", f"No car for {t.direction.lower()} of {t.guest_name} ({when})"])
    for name, capacity, people, spare, _ in _capacity(d):
        if spare < 0:
            found.append(["Urgent", "Stay", f"{name}: {people} people, holds {capacity}"])
    for name, needed, have in _vehicle_need(d):
        if needed > have:
            found.append(["Urgent", "Action plan", f"{name}: {needed} needed, only {have}"])
    for e in d.entries:
        lines = d.lines_of(e.id)
        # A signed store form may differ from its lines by a rupee or two, because its rates are rounded.
        if lines and abs(sum(x.amount for x in lines) - e.amount) > 2:
            found.append(["Urgent", "Money", f"PO {e.po_no or nice(e.date)}: amount differs from its expense lines"])
    for e, _count, _used, left in advance_totals(d):
        if left < 0:
            label = advance_label(e.date, e.amount, e.note)
            found.append(["Urgent", "Money", f"{label}: ₹{-left:,.0f} more is paid from it than it holds"])
    if d.balance["balance"] < 0:
        found.append(["Urgent", "Money", "Balance in hand is below zero"])
    for x in d.expenses:
        no = norm_vehicle(x.vehicle_no)
        what = f"{nice(x.date)} {x.category} ₹{x.amount:,.0f} paid to {x.paid_to or '?'}"
        if x.category in FUEL and not no:
            found.append(["Check", "Expenses", f"Fuel with no vehicle: {what}"])
        elif x.category in FUEL and no not in d.vehicle_by_no and no not in PERSONAL:
            found.append(["Check", "Expenses", f"Unknown vehicle {x.vehicle_no}: {what}"])
    vehicle_no = lambda r: d.vehicle_by_id[r.vehicle_id].vehicle_no if r.vehicle_id in d.vehicle_by_id else "?"
    for r, closing in fuel.km_gaps(d.register):
        found.append(["Check", "Km", f"{vehicle_no(r)} on {nice(r.date)}: opening km {r.opening_km:g}, "
                                     f"but the last closing km was {closing:g}"])
    today = dt.date.today()
    for r in d.register:
        if r.opening_km is not None and r.closing_km is None and r.date < today:
            found.append(["Check", "Km", f"{vehicle_no(r)} on {nice(r.date)} ({r.person_name}): no closing km"])
    for v in d.vehicles:
        t = fuel.track(v, d.register, d.expenses)
        if t and t.fuel_left is not None and t.fuel_left < 0:
            found.append(["Check", "Fuel", f"{v.vehicle_no}: fuel left is below zero ({t.fuel_left:g} L). "
                                           "A reading, a fuel bill or the start fuel may be wrong"])
        if t and t.fuel_left is not None and v.tank_litres and t.fuel_left > v.tank_litres + 0.5:
            found.append(["Check", "Fuel", f"{v.vehicle_no}: fuel left ({t.fuel_left:g} L) is more than the tank holds "
                                           f"({v.tank_litres:g} L)"])
        for day, before, after, filled in (t.went_up if t else []):
            found.append(["Check", "Fuel", f"{v.vehicle_no} on {nice(day)}: fuel left went from {before:g} L to {after:g} L "
                                           f"with only {filled:g} L of fuel bills in between. A bill or a reading may be missing or wrong"])
        for r, expected_left, typed in (t.parked if t else []):
            found.append(["Check", "Fuel", f"{v.vehicle_no} on {nice(r.date)}: opening fuel {typed:g} L, but about "
                                           f"{expected_left:g} L was expected. Fuel may have gone while parked, or a bill is missing"])
        if t and not v.expected_kmpl:
            found.append(["Check", "Fuel", f"{v.vehicle_no}: no expected average (km/L) in the Vehicle Master"])
        if t:
            recent = fuel.compare([g for g in t.legs if g["trip"].date >= today - dt.timedelta(days=30)])
            if recent["over"] and recent["km"] >= 100:
                found.append(["Check", "Fuel", f"{v.vehicle_no}: last 30 days {recent['actual']:g} L used for {recent['km']:g} km, "
                                               f"expected {recent['expected']:g} L ({recent['pct']}% more). "
                                               "Check the readings and bills, or the vehicle"])
        trip_days = {r.date for r in d.register if r.vehicle_id == v.id}
        for x in (t.fills if t else []):
            if not x.trip_id and x.date in trip_days:
                found.append(["Check", "Fuel", f"{v.vehicle_no} on {nice(x.date)}: fuel bill of {x.qty or 0:g} L "
                                               f"(₹{x.amount:,.0f}) is not linked to a trip"])
        for since, day, used in (t.too_much if t else []):
            found.append(["Check", "Fuel", f"{v.vehicle_no}: {used:g} L used from {nice(since)} to {nice(day)}, more than "
                                           f"the tank holds ({v.tank_litres:g} L). A reading may be wrong"])
    return found


def vehicle_km_fuel(d: Data):
    """The same figures as the Dashboard section "Vehicle km and fuel" (one calculation, fuel.all_figures)."""
    show = lambda v: "" if v is None else v
    found, _ = fuel.all_figures(d.vehicles, d.register, d.expenses, d.start, d.end)
    summary, days, trips, periods = [], [], [], []
    for f in found:
        r, no = f["row"], f["row"]["vehicle_no"]
        c = r["compare"]
        summary.append([no, r["model"], r["km"], r["approx_km"] or "", r["litres"], r["rupees"], show(r["average"]),
                        show(r["per_km"]), show(r["fuel_left"]), show(r["expected_kmpl"]), show(r["expected_all"]),
                        show(c["actual"]), show(c["diff"]), r["note"]])
        for day, x in f["days"].items():
            days.append([day.isoformat(), no, show(x["opening"]), show(x["closing"]), x["km"], x["approx_km"] or "",
                         x["litres"], x["rupees"], show(x["used"]), show(x["left"]), show(x["expected"]), show(x["actual"])])
        for g in f["legs"]:
            t = fuel.leg_row(g)
            trips.append([t["date"], t["time"], no, t["person"], show(t["opening_km"]), show(t["closing_km"]),
                          f"≈{t['km']:g}" if t["approx"] else t["km"], show(t["opening_fuel"]), t["refuels"] or "",
                          show(t["closing_fuel"]), show(t["actual"]), show(t["expected"]), show(t["diff"]),
                          "more than 15% over" if t["over"] else "approx km (no readings)" if t["approx"] else ""])
        inside = lambda day: (not d.start or day >= d.start) and (not d.end or day <= d.end)
        periods += [[no, a.isoformat(), b.isoformat(), k, l, round(k / l, 2)]
                    for a, b, k, l in (f["track"].periods if f["track"] else []) if inside(b)]
    days.sort(key=lambda r: (r[0], r[1]))
    trips.sort(key=lambda r: (r[0], r[1], r[2]))
    return [table("Vehicles", ["Vehicle no.", "Model", "Km run", "Approx km (no readings)", "Fuel filled (L)", "Fuel ₹",
                               "Average km/L (approx, all time)", "₹ per km", "Fuel left now (approx L)", "Expected km/L",
                               "Expected fuel (L)", "Actual fuel used (approx L)", "Difference (L)", "Note"],
                  summary, total_of(summary, [2, 4, 5])),
            table("By day", ["Date", "Vehicle no.", "Opening km", "Closing km", "Km run", "Approx km", "Fuel filled (L)",
                             "Fuel ₹", "Fuel used (approx L)", "Fuel left (approx L)", "Expected fuel (L)",
                             "Actual fuel used (approx L)"], days, total_of(days, [4, 6, 7])),
            table("Trips", ["Date", "Time", "Vehicle no.", "Name", "Opening km", "Closing km", "Km run", "Opening fuel (L)",
                            "Refuels (L)", "Closing fuel (L)", "Actual used (approx L)", "Expected (L)", "Difference (L)", "Note"],
                  trips),
            table("Average by reading", ["Vehicle no.", "From", "To", "Km", "Fuel used (approx L)",
                                         "Km per litre (approx)"], periods)]


def checks_report(d: Data):
    return [table("Checks", ["Level", "Area", "What to check"], checks(d))]


REPORTS = {
    "money-by-day": ("Money by day", money_by_day),
    "advances-pos": ("Advances and POs", advances_and_pos),
    "advance-use": ("Advance use and Store", advance_use),
    "po-not-generated": ("PO not generated", po_not_generated),
    "expenses": ("Expenses", expenses_report),
    "fuel-vehicle": ("Fuel and vehicle-wise", fuel_by_vehicle),
    "vehicle-km-fuel": ("Vehicle km and fuel", vehicle_km_fuel),
    "spend-by-person": ("Spend by person", spend_by_person),
    "spend-by-department": ("Spend by department", spend_by_department),
    "personal-vehicles": ("Personal vehicles", personal_vehicles),
    "vehicle-master": ("Vehicle Master", vehicle_master),
    "drivers": ("Drivers", drivers_report),
    "attendance": ("Driver attendance", attendance_report),
    "guests": ("Guests", guests_report),
    "teams": ("Teams and stay", teams_report),
    "daily-needs": ("Daily needs", daily_needs),
    "checks": ("Checks", checks_report),
}


def spend_breakdown(days, today):
    """Where the money went: by category (adds up to total spent) and the last 10 days with spending."""
    by_category = defaultdict(float)
    for categories in days.values():
        for category, amount in categories.items():
            by_category[category] += amount
    recent = sorted(day for day in days if day <= today)[-10:]
    return {"by_category": sorted(([c, r2(a)] for c, a in by_category.items() if a), key=lambda x: -x[1]),
            "by_day": [[day.isoformat(), r2(sum(days[day].values()))] for day in recent]}


def vehicle_day(d: Data, day):
    """Vehicles for one day. The action plan gives teams a number of vehicles, not particular ones."""
    active = [p for p in d.plans if p.from_date and p.from_date <= day and (not p.to_date or day <= p.to_date)]
    trips = sorted((t for t in d.trips if t.date == day and t.status != "Cancelled"), key=_trip_when)
    demos = [x for x in d.demos if x.date == day and x.status != "Cancelled"]
    on_trip = {t.vehicle_id for t in [*trips, *demos] if t.vehicle_id}
    # given to staff on the Vehicle Register and not returned by then (as on the Vehicle Status screen)
    with_staff = {r.vehicle_id for r in d.register if r.date <= day and r.time_in is None} - on_trip
    rows = []
    for wheels, label, field in (("4W", "4 Wheelers", "four_wh"), ("2W", "2 Wheelers", "two_wh")):
        own = [v for v in d.vehicles if v.wheels == wheels]
        teams = sum(getattr(p, field) for p in active)
        guests = sum(1 for v in own if v.id in on_trip)
        staff = sum(1 for v in own if v.id in with_staff)
        rows.append({"type": label, "total": len(own), "with_driver": sum(1 for v in own if v.driver_id or v.rider_name),
                     "teams": teams, "guests": guests, "staff": staff, "free": len(own) - teams - guests - staff,
                     "whole_plan": sum(getattr(p, field) for p in d.plans)})
    # Vehicles of each department (Vehicle Master): how many, and how many are out on that day (trips, demos, staff).
    by_department = defaultdict(lambda: {"four": 0, "two": 0, "out": 0})
    for v in d.vehicles:
        line = by_department[v.department or "(not allocated)"]
        line["four" if v.wheels == "4W" else "two"] += 1
        line["out"] += v.id in on_trip or v.id in with_staff
    departments = sorted(([name, x["four"], x["two"], x["four"] + x["two"], x["out"], x["four"] + x["two"] - x["out"]]
                          for name, x in by_department.items()), key=lambda r: (r[0] == "(not allocated)", r[0].upper()))
    listed = [(t.time, t.direction, t.guest_name, t) for t in trips]
    listed += [(x.pickup_time or x.start_time, "Demo", x.location, x) for x in demos]
    listed.sort(key=lambda line: line[0] or dt.time.max)
    return {"day": day.isoformat(), "rows": rows, "buses": sum(p.bus for p in active), "departments": departments,
            "trips": [{"time": time.strftime("%H:%M") if time else "", "direction": kind, "guest": name,
                       "car": d.vehicle_no(row), "driver": d.driver_name(row.driver_id)}
                      for time, kind, name, row in listed]}


def attendance_day(d: Data, day):
    marks = {a.driver_id: a.status for a in d.attendance if a.date == day}
    drivers = [x for x in d.drivers if x.active or x.id in marks]  # a mark still counts if made inactive later
    counts = {status: sum(1 for x in drivers if marks.get(x.id) == status) for status in ATTENDANCE}
    away = [{"name": x.name, "status": marks[x.id]} for x in drivers if marks.get(x.id) in ("Leave", "Absent")]
    # A driver who is away but still has a guest trip or demo that day needs to be replaced.
    clashes = [f"{d.driver_name(t.driver_id)} ({marks[t.driver_id].lower()}): {t.direction.lower()} of {t.guest_name}"
               for t in d.trips
               if t.date == day and t.status == "Pending" and marks.get(t.driver_id) in ("Leave", "Absent")]
    clashes += [f"{d.driver_name(x.driver_id)} ({marks[x.driver_id].lower()}): demo at {x.location}"
                for x in d.demos
                if x.date == day and x.status == "Pending" and marks.get(x.driver_id) in ("Leave", "Absent")]
    return {"total": len(drivers), "counts": counts, "not_marked": sum(1 for x in drivers if x.id not in marks),
            "away": away, "clashes": clashes}


def work_to_do(d: Data, today, not_marked, to_check):
    """What is still open, each with the screen where it is done. Only lines with something in them."""
    pending = [t for t in d.trips if t.status == "Pending"]
    unbilled = [x for x in d.expenses if x.po_id is None]
    items = []

    def add(label, found, page, money_of=None, count=None):
        count = len(found) if count is None else count
        if count:
            amount = r2(sum(x.amount for x in money_of)) if money_of else None
            items.append({"label": label, "count": count, "amount": amount, "page": page})

    # One line for arrivals and one for departures, as each has its own screen.
    for label, found in (
            ("Today's {}", [t for t in pending if t.date == today]),
            ("Close old {}", [t for t in pending if t.date and t.date < today]),
            ("Assign car: {}", [t for t in pending if t.needs_car and not t.vehicle_id]),
            ("Add date: {}", [t for t in pending if not t.date])):
        for direction, page in (("Arrival", "arrivals"), ("Departure", "departures")):
            add(label.format(f"{direction.lower()}s"), [t for t in found if t.direction == direction], page)
    add("Mark attendance", [], "attendance", count=not_marked)
    add("Create PO request", unbilled, "expenses", unbilled)
    add("Check entries", [], "reports/checks", count=to_check)
    return items


def summary(d: Data, now=None, day=None):
    now = now or dt.datetime.now()
    today = now.date()
    days = spend_by_day(d)
    money_info = dict(d.balance)
    money_info["spent_today"] = r2(sum(days[today].values())) if today in days else 0
    spend_dates = [day for day in days if day <= today]
    average = 0.0
    if spend_dates:
        span = (today - min(spend_dates)).days + 1  # quiet days since the last spend count too
        average = sum(sum(days[day].values()) for day in spend_dates) / span
    money_info["average_per_day"] = round(average)
    money_info["from_store"] = r2(sum(x.amount for x in d.expenses if x.from_store))
    money_info["runs_out_on"] = None
    if average > 0 and 0 < d.balance["balance"] / average <= 3650:
        money_info["runs_out_on"] = (today + dt.timedelta(days=int(d.balance["balance"] / average))).isoformat()

    def soon(t):
        if not t.date or t.status != "Pending":
            return False
        when = dt.datetime.combine(t.date, t.time or dt.time(23, 59))
        return now <= when <= now + dt.timedelta(hours=48)

    def trip_info(t):
        return {"date": t.date.isoformat(), "time": t.time.strftime("%H:%M") if t.time else "",
                "guest": t.guest_name, "count": t.guest_count,
                "place": t.to_place if t.direction == "Arrival" else t.from_place,
                "car": d.vehicle_no(t), "driver": d.driver_name(t.driver_id)}

    upcoming = sorted(filter(soon, d.trips), key=_trip_when)
    pending = [t for t in d.trips if t.status == "Pending"]
    need = _vehicle_need(d)
    all_checks = checks(d)
    attendance = attendance_day(d, today)
    to_check = sum(1 for c in all_checks if c[0] == "Check")
    return {
        "spend": spend_breakdown(days, today),
        "vehicle_day": vehicle_day(d, day or today),
        "attendance": attendance,
        "work": work_to_do(d, today, attendance["not_marked"], to_check),
        "money": money_info,
        "arrivals": [trip_info(t) for t in upcoming if t.direction == "Arrival"],
        "departures": [trip_info(t) for t in upcoming if t.direction == "Departure"],
        "pending_trips": len(pending),
        "no_car": sum(1 for t in pending if t.needs_car and not t.vehicle_id),
        "vehicles": {"two": need[0][2], "four": need[1][2]},
        "team_members": sum(p.strength for p in d.plans),
        "needed": {"two": need[0][1], "four": need[1][1], "bus": sum(p.bus for p in d.plans)},
        "attention": [c for c in all_checks if c[0] == "Urgent"],
        "to_check": to_check,
    }


@router.get("/summary")
def get_summary(day: dt.date | None = None, session: Session = Depends(get_session)):
    return summary(Data(session), day=day)


def build(d: Data, name: str):
    title, make = REPORTS[name]
    return {"name": name, "title": title, "tables": make(d)}


def _xlsx(content: bytes, filename: str):
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}-{dt.date.today()}.xlsx"'})


@router.get("/reports")
def list_reports():
    return [{"name": name, "title": title} for name, (title, _) in REPORTS.items()]


@router.get("/reports/full.xlsx")
def full_report(start: dt.date | None = None, end: dt.date | None = None,
                session: Session = Depends(get_session)):
    d = Data(session, start, end)
    return _xlsx(export_xlsx.workbook([t for name in REPORTS for t in build(d, name)["tables"]]), "STH-full-report")


@router.get("/reports/{name}.xlsx")
def report_xlsx(name: str, start: dt.date | None = None, end: dt.date | None = None,
                session: Session = Depends(get_session)):
    if name not in REPORTS:
        raise HTTPException(404, "No such report")
    return _xlsx(export_xlsx.workbook(build(Data(session, start, end), name)["tables"]), f"STH-{name}")


@router.get("/reports/{name}")
def report(name: str, start: dt.date | None = None, end: dt.date | None = None,
           session: Session = Depends(get_session)):
    if name not in REPORTS:
        raise HTTPException(404, "No such report")
    return build(Data(session, start, end), name)


@router.get("/export.xlsx")
def export_all(session: Session = Depends(get_session)):
    return _xlsx(export_xlsx.all_tables(session), "STH-all-data")
