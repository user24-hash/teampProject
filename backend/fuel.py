"""Km from the Vehicle Register readings, and fuel from the fuel expenses: average km per litre and fuel left.

Nothing is stored: it is worked out again each time, so an edited trip or bill corrects everything after it.
A fill counts at the start of its day (expenses have no time).
The fuel in the tank is known at these points: the fuel at start, each "fuel left" read after a trip, and each
"tank filled to full" bill (when the tank size is known). Between two such points the vehicle used
level before + litres filled - level after, for the km run in between; the average adds all of these up.
With no such stretch yet: two full tanks give the average, and before that a rough one (km / litres filled).
"""
import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

import bookings
import contacts
import money
from db import get_session
from models import FUEL, Expense, Vehicle, VehicleUse, VehicleUseBase, norm_vehicle

router = APIRouter(prefix="/api/fuel", tags=["fuel"])


def order(trip: VehicleUse):
    return (trip.date, trip.time_out or dt.time.min, trip.id or 0)


def km(trip: VehicleUse) -> float:
    return round(trip.closing_km - trip.opening_km, 1)


@dataclass
class Track:
    vehicle: Vehicle
    trips: list = field(default_factory=list)  # (trip, km, fuel used or None, fuel left after or None)
    fills: list = field(default_factory=list)
    periods: list = field(default_factory=list)  # (from date, to date, km, litres used)
    average: float | None = None
    rough: bool = False
    fuel_left: float | None = None
    days: dict = field(default_factory=dict)  # date -> {opening, closing, km, litres, rupees, used, left}
    went_up: list = field(default_factory=list)  # (date, level before, level after, litres filled in between)
    too_much: list = field(default_factory=list)  # (from date, to date, litres used) more than the tank holds
    parked: list = field(default_factory=list)  # (trip, fuel the app expected at the start, opening fuel typed)
    legs: list = field(default_factory=list)  # one dict per trip: km, opening, refuels, closing, actual, expected, left


def fills_of(vehicle: Vehicle, expenses) -> list:
    return sorted((x for x in expenses if x.category in FUEL and norm_vehicle(x.vehicle_no) == vehicle.vehicle_no),
                  key=lambda x: (x.date, x.id or 0))


def tracked_on(vehicle: Vehicle | None, day) -> bool:
    return bool(vehicle and vehicle.fuel_start_date and not vehicle.no_fuel_tracking and day and day >= vehicle.fuel_start_date)


def check_reading(session: Session, item, vehicle: Vehicle | None = None):
    """A tracked vehicle (bike or car): opening km and fuel when it goes out, closing km and fuel when it is back."""
    vehicle = vehicle or session.get(Vehicle, item.vehicle_id)
    if tracked_on(vehicle, item.date):
        if item.opening_km is None or item.opening_fuel is None:
            raise HTTPException(422, "Enter the opening km and the opening fuel (L): this vehicle's fuel is tracked.")
        if (item.closing_km is not None or item.time_in is not None) and (item.closing_km is None or item.closing_fuel is None):
            raise HTTPException(422, "Enter the closing km and the closing fuel (L) when the vehicle is back.")
    for value, word in ((item.opening_fuel, "Opening"), (item.closing_fuel, "Closing")):
        if vehicle and vehicle.tank_litres and value is not None and value > vehicle.tank_litres:
            raise HTTPException(422, f"{word} fuel cannot be more than the tank ({vehicle.tank_litres:g} L).")


def check_trip(session: Session, item):
    """An expense linked to a trip: the trip's vehicle, on the trip date or the day after (past midnight)."""
    if not item.trip_id:
        return
    trip = session.get(VehicleUse, item.trip_id)
    vehicle = trip and session.get(Vehicle, trip.vehicle_id)
    if not vehicle:
        raise HTTPException(422, "That trip is no longer in the Vehicle Register. Pick another trip.")
    if not item.vehicle_no:
        item.vehicle_no, item.wheels = vehicle.vehicle_no, item.wheels or vehicle.wheels
    elif norm_vehicle(item.vehicle_no) != vehicle.vehicle_no:
        raise HTTPException(422, f"This expense is linked to a trip of {vehicle.vehicle_no}. Clear the Trip or pick that vehicle.")
    if not trip.date <= item.date <= trip.date + dt.timedelta(days=1):
        raise HTTPException(422, f"The trip is on {trip.date:%d-%m-%Y}: the expense date must be that day or the next.")


def events(fills, trips):
    """Fills and trips in the order they happened. A trip is a start (opening fuel), the fills linked to it, and an
    end (closing fuel). A fill not linked (or linked to a trip not counted here) is at the start of its day."""
    counted = {r.id for r in trips}
    inside = defaultdict(list)
    out = []
    for x in fills:
        if x.trip_id in counted:
            inside[x.trip_id].append(x)
        else:
            out.append(((x.date, 0, dt.time.min, x.id or 0), "fill", x))
    for r in trips:
        day, time, rid = order(r)
        out.append(((day, 1, time, rid, 0), "start", r))
        out += [((day, 1, time, rid, 1, x.id or 0), "fill", x) for x in inside[r.id]]
        out.append(((day, 1, time, rid, 2), "end", r))
    out.sort(key=lambda e: e[0])
    return [(key[0], kind, thing) for key, kind, thing in out]  # (day, kind, row)


def _stretches(t: Track, vehicle: Vehicle, happened):
    """The stretches between two known fuel levels: (from, to, km, used)."""
    tank = vehicle.tank_litres
    level, since, km_run, litres = vehicle.start_fuel, vehicle.fuel_start_date, 0.0, 0.0
    out = []

    def close(day, new_level, by_reading):
        nonlocal level, since, km_run, litres
        if level is not None:
            used = round(level + litres - new_level, 2)
            if used > 0 and km_run > 0:
                out.append((since, day, round(km_run, 1), used))
                if tank and used > tank + 0.5:
                    t.too_much.append((since, day, used))
            elif used < -0.5 and by_reading and km_run > 0:
                t.went_up.append((day, level, new_level, round(litres, 2)))
        level, since, km_run, litres = new_level, day, 0.0, 0.0

    for day, kind, x in happened:
        if kind == "fill":
            litres += x.qty or 0
            if x.full_tank and tank:
                close(day, tank, False)
        elif kind == "start":
            if x.opening_fuel is not None:
                close(day, x.opening_fuel, False)  # a gap from the last closing is the parked check, not use
        else:
            km_run += km(x)
            if x.closing_fuel is not None:
                close(day, x.closing_fuel, True)
    return out


def _full_to_full(happened):
    """Between two "tank full" fills the vehicle used the litres after the first, up to and including the second."""
    out, began, since, km_run, litres = [], False, None, 0.0, 0.0
    for day, kind, x in happened:
        if kind == "fill":
            if began:
                litres += x.qty or 0
            if x.full_tank:
                if began and litres > 0:
                    out.append((since, day, round(km_run, 1), round(litres, 2)))
                began, since, km_run, litres = True, day, 0.0, 0.0
        elif kind == "end" and began:
            km_run += km(x)
    return out


def over(actual, expected, by=0.15) -> bool:
    """Used more than 15% above what was expected."""
    return actual is not None and expected is not None and actual > expected * (1 + by)


def track(vehicle: Vehicle, register, expenses) -> Track | None:
    """None when the vehicle's fuel is not tracked."""
    start = vehicle.fuel_start_date
    if not start or vehicle.no_fuel_tracking:
        return None
    t = Track(vehicle)
    t.fills = [x for x in fills_of(vehicle, expenses) if x.date >= start]
    trips = sorted((r for r in register if r.vehicle_id == vehicle.id and r.date >= start
                    and r.opening_km is not None and r.closing_km is not None), key=order)
    happened = events(t.fills, trips)

    t.periods = _stretches(t, vehicle, happened) or _full_to_full(happened)
    period_km, period_litres = sum(p[2] for p in t.periods), sum(p[3] for p in t.periods)
    if period_km > 0 and period_litres > 0:
        t.average = round(period_km / period_litres, 2)
    else:
        total_km, total_litres = sum(km(r) for r in trips), sum(x.qty or 0 for x in t.fills)
        if total_km > 0 and total_litres > 0:
            t.average, t.rough = round(total_km / total_litres, 2), True
    known = t.average is not None and not t.rough
    expect = vehicle.expected_kmpl

    # Fuel left, event by event: a reading sets it; otherwise km / average is taken off (only with a real average).
    left = vehicle.start_fuel
    per_day = defaultdict(lambda: {"trips": [], "used": [], "left": None, "actual": 0.0, "expected": 0.0, "measured": False})
    leg = {}
    for day, kind, x in happened:
        if kind == "fill":
            if x.full_tank and vehicle.tank_litres:
                left = vehicle.tank_litres
            elif left is not None:
                left += x.qty or 0
            if leg:
                leg["refuels"] = round(leg["refuels"] + (x.qty or 0), 2)
        elif kind == "start":
            if x.opening_fuel is not None:
                if left is not None and abs(left - x.opening_fuel) > 0.4:
                    t.parked.append((x, round(left, 2), x.opening_fuel))
                left = x.opening_fuel
            leg = {"trip": x, "km": km(x), "opening": None if left is None else round(left, 2), "refuels": 0.0}
        else:
            before = None if left is None else left
            if x.closing_fuel is not None:
                used = None if before is None else round(before - x.closing_fuel, 2)
                left = x.closing_fuel
            else:
                used = round(km(x) / t.average, 2) if known else None
                left = None if (before is None or used is None) else before - used
            measured = x.closing_fuel is not None and used is not None
            expected = round(km(x) / expect, 2) if expect else None
            leg.update({"closing": x.closing_fuel, "actual": used if measured else None, "expected": expected,
                        "left": None if left is None else round(left, 2), "over": over(used if measured else None, expected)})
            t.legs.append(leg)
            t.trips.append((x, km(x), used, leg["left"]))
            d = per_day[day]
            d["trips"].append(x)
            d["used"].append(used)
            if expected is not None:  # expected needs only the km; actual needs the fuel readings
                d["expected"] += expected
            if measured:
                d["actual"] += used
                d["measured"] = True
            leg = {}
        per_day[day]["left"] = None if left is None else round(left, 2)
    by_bill_date = defaultdict(list)
    for x in t.fills:
        by_bill_date[x.date].append(x)
    for day in sorted(set(per_day) | set(by_bill_date)):
        d, fills = per_day[day], by_bill_date[day]
        day_trips = d["trips"]
        t.days[day] = {
            "opening": day_trips[0].opening_km if day_trips else None,
            "closing": day_trips[-1].closing_km if day_trips else None,
            "km": round(sum(km(r) for r in day_trips), 1),
            "litres": round(sum(x.qty or 0 for x in fills), 2),
            "rupees": round(sum(x.amount for x in fills), 2),
            "used": round(sum(d["used"]), 2) if None not in d["used"] else None,
            "left": d["left"] if day in per_day else None,
            "actual": round(d["actual"], 2) if d["measured"] else None,
            "expected": round(d["expected"], 2) if d["expected"] else None,
        }
    running = vehicle.start_fuel  # a day with only a bill after the last event keeps the running level
    for day in sorted(t.days):
        if day in per_day:
            running = t.days[day]["left"]
        else:
            t.days[day]["left"] = running
    t.fuel_left = None if left is None else round(left, 2)
    return t


def compare(legs) -> dict:
    """Actual against expected over the trips that have both: km, litres each way, difference in L and %."""
    both = [g for g in legs if g.get("actual") is not None and g.get("expected") is not None]
    run = round(sum(g["km"] for g in both), 1)
    actual, expected = round(sum(g["actual"] for g in both), 2), round(sum(g["expected"] for g in both), 2)
    diff = round(actual - expected, 2) if both else None
    return {"km": run, "actual": actual if both else None, "expected": expected if both else None, "diff": diff,
            "pct": round(100 * diff / expected) if both and expected else None, "over": over(actual, expected) if both else False}


def trip_label(r: VehicleUse) -> str:
    when = r.time_out.strftime("%I:%M %p") if r.time_out else "no time"
    km_part = f" · {r.opening_km:g} → {r.closing_km:g}" if r.opening_km is not None and r.closing_km is not None else ""
    return f"{r.date:%d-%m-%Y} · {when} · {r.person_name}{km_part}"


def last_reading(register, vehicle_id: int, before_id: int | None = None):
    """The vehicle's last trip with a meter reading: (closing km or None, still open?, date)."""
    read = sorted((r for r in register if r.vehicle_id == vehicle_id and r.opening_km is not None and r.id != before_id),
                  key=order)
    if not read:
        return None, False, None
    last = read[-1]
    return last.closing_km, last.closing_km is None, last.date


def km_gaps(register):
    """(trip, previous closing km) where a trip does not start at the vehicle's last closing km."""
    out = []
    by_vehicle = defaultdict(list)
    for r in register:
        if r.opening_km is not None:
            by_vehicle[r.vehicle_id].append(r)
    for trips in by_vehicle.values():
        trips.sort(key=order)
        for before, after in zip(trips, trips[1:]):
            if before.closing_km is not None and abs(after.opening_km - before.closing_km) > 0.05:
                out.append((after, before.closing_km))
    return out


@router.get("/last-km")
def last_km(vehicle_id: int, trip_id: int | None = None, session: Session = Depends(get_session)):
    """For the Vehicle Register form: the last readings, the fuel the app expects in the tank now (the opening
    fuel of a new trip), the vehicle's set-up, and (editing a trip) the litres refuelled on that trip."""
    register = session.exec(select(VehicleUse).where(VehicleUse.vehicle_id == vehicle_id)).all()
    closing, still_open, date = last_reading(register, vehicle_id, trip_id)
    read = sorted((r for r in register if r.closing_fuel is not None and r.id != trip_id), key=order)
    vehicle = session.get(Vehicle, vehicle_id)
    t = vehicle and track(vehicle, register, session.exec(select(Expense)).all())
    refuels = sum(x.qty or 0 for x in session.exec(select(Expense).where(Expense.trip_id == trip_id)).all()
                  if x.category in FUEL) if trip_id else 0
    return {"last_km": closing, "open": still_open, "date": date,
            "last_fuel": read[-1].closing_fuel if read else None, "fuel_date": read[-1].date if read else None,
            "fuel_estimate": t.fuel_left if t else None, "tracked": t is not None,
            "setup_needed": bool(vehicle and not vehicle.fuel_start_date and not vehicle.no_fuel_tracking),
            "tank_litres": vehicle.tank_litres if vehicle else None,
            "expected_kmpl": vehicle.expected_kmpl if vehicle else None, "refuels": round(refuels, 2)}


class Setup(BaseModel):
    tank_litres: Optional[float] = Field(default=None, gt=0, le=10_000)
    expected_kmpl: Optional[float] = Field(default=None, gt=0, le=1000)
    no_fuel_tracking: bool = False


class TripWithSetup(BaseModel):
    trip: VehicleUseBase
    setup: Setup
    trip_id: Optional[int] = None  # editing a trip saved before its vehicle was set up
    rev: Optional[str] = None  # that trip as the form saw it


@router.post("/register-with-setup", status_code=201)
def register_with_setup(body: TripWithSetup, session: Session = Depends(get_session)):
    """A trip of a vehicle with no fuel set-up (a new one, or one being edited): the set-up goes to the Vehicle Master
    and the trip is saved, in one go (if either is refused, neither is saved). The trip's opening fuel is the starting fuel."""
    from crud import revision  # crud imports this module

    trip, setup = body.trip, body.setup
    with money.lock:
        existing = None
        if body.trip_id is not None:
            existing = session.get(VehicleUse, body.trip_id)
            if not existing:
                raise HTTPException(404, "This trip is no longer in the Vehicle Register.")
            if body.rev and body.rev != revision(existing):
                raise HTTPException(409, "Someone else changed this after you opened it. Close this form and open it again.")
        vehicle = session.get(Vehicle, trip.vehicle_id)
        if not vehicle:
            raise HTTPException(422, "Pick a vehicle from the Vehicle Master.")
        if vehicle.fuel_start_date or vehicle.no_fuel_tracking:
            raise HTTPException(409, f"{vehicle.vehicle_no} is already set up. Close this form and open it again.")
        if setup.no_fuel_tracking:
            vehicle.no_fuel_tracking = True
        else:
            if not setup.tank_litres or not setup.expected_kmpl:
                raise HTTPException(422, "Enter the tank size and the expected average, or tick Don't track fuel.")
            if trip.opening_fuel is None:
                raise HTTPException(422, "Enter the opening fuel (L): it is the starting fuel of this vehicle.")
            vehicle.tank_litres, vehicle.expected_kmpl = setup.tank_litres, setup.expected_kmpl
            vehicle.start_fuel, vehicle.fuel_start_date = trip.opening_fuel, trip.date
        check_reading(session, trip, vehicle)
        bookings.check_given(session, trip, existing.id if existing else None)
        trip.department = contacts.department_in_master(session, trip.department, existing.department if existing else "")
        row = existing or VehicleUse()
        for name, value in trip.model_dump().items():
            setattr(row, name, value)
        row.wheels = vehicle.wheels
        if row.wheels != "4W":
            row.driver_id = None
        session.add(vehicle)
        session.add(row)
        session.commit()
    session.refresh(row)
    return row


@router.get("/vehicles")
def vehicles(session: Session = Depends(get_session)):
    """One line per vehicle: last km, and for a tracked one the average and fuel left."""
    register = session.exec(select(VehicleUse)).all()
    expenses = session.exec(select(Expense)).all()
    out = []
    for v in session.exec(select(Vehicle).order_by(Vehicle.id)).all():
        closing, still_open, _ = last_reading(register, v.id)
        t = track(v, register, expenses)
        out.append({"vehicle_id": v.id, "vehicle_no": v.vehicle_no, "wheels": v.wheels, "model": v.model,
                    "last_km": closing, "open_trip": still_open, "tracked": t is not None,
                    "tank_litres": v.tank_litres, "average": t.average if t else None, "rough": bool(t and t.rough),
                    "fuel_left": t.fuel_left if t else None, "expected_kmpl": v.expected_kmpl,
                    "no_fuel_tracking": v.no_fuel_tracking})
    return out


def plain(text) -> str:
    return "".join(str(text or "").split()).upper()


def figures(vehicle: Vehicle, register, expenses):
    """Everything the Dashboard and the report show for one vehicle, from one place.
    Km run and expected fuel: every trip with km readings, any date (a trip with only an approx km counts as approx).
    Fuel filled: all the vehicle's fuel bills. Fuel used, average and fuel left: the readings, from the fuel start date.
    Returns (track or None, legs: one per trip, days: {date: ...}, bills)."""
    t = track(vehicle, register, expenses)
    measured = {g["trip"].id: g for g in (t.legs if t else [])}
    expect = vehicle.expected_kmpl
    bills = fills_of(vehicle, expenses)
    legs = []
    for r in sorted((r for r in register if r.vehicle_id == vehicle.id), key=order):
        if r.id in measured:
            legs.append(dict(measured[r.id], approx=False))
        elif r.opening_km is not None and r.closing_km is not None:
            legs.append({"trip": r, "km": km(r), "approx": False, "opening": None, "refuels": 0.0, "closing": None,
                         "actual": None, "expected": round(km(r) / expect, 2) if expect else None, "left": None, "over": False})
        elif r.approx_km:
            legs.append({"trip": r, "km": r.approx_km, "approx": True, "opening": None, "refuels": 0.0, "closing": None,
                         "actual": None, "expected": None, "left": None, "over": False})
    days = {}
    blank = lambda: {"opening": None, "closing": None, "km": 0.0, "approx_km": 0.0, "litres": 0.0, "rupees": 0.0,
                     "used": None, "left": None, "expected": None, "actual": None}
    for g in legs:
        r, d = g["trip"], days.setdefault(g["trip"].date, blank())
        if g["approx"]:
            d["approx_km"] = round(d["approx_km"] + g["km"], 1)
            continue
        d["opening"] = r.opening_km if d["opening"] is None else d["opening"]
        d["closing"] = r.closing_km
        d["km"] = round(d["km"] + g["km"], 1)
        if g["expected"] is not None:
            d["expected"] = round((d["expected"] or 0) + g["expected"], 2)
        if g["actual"] is not None:
            d["actual"] = round((d["actual"] or 0) + g["actual"], 2)
    for x in bills:
        d = days.setdefault(x.date, blank())
        d["litres"] = round(d["litres"] + (x.qty or 0), 2)
        d["rupees"] = round(d["rupees"] + x.amount, 2)
    for day, tracked_day in (t.days.items() if t else []):  # fuel used on the day and fuel left at its end
        if day in days:
            days[day]["used"], days[day]["left"] = tracked_day["used"], tracked_day["left"]
    return t, legs, dict(sorted(days.items())), bills


def vehicle_row(vehicle: Vehicle, t, legs, days, bills, start=None, end=None) -> dict:
    """One vehicle over the chosen dates (empty: all). Average and fuel left are always the latest (all time)."""
    inside = lambda day: (not start or day >= start) and (not end or day <= end)
    legs = [g for g in legs if inside(g["trip"].date)]
    bills_in = [x for x in bills if inside(x.date)]
    litres = round(sum(x.qty or 0 for x in bills_in), 2)
    rupees = round(sum(x.amount for x in bills_in), 2)
    # the price of a litre: from the bills in these dates, else from all the vehicle's bills
    priced = bills_in if litres else bills
    priced_litres = sum(x.qty or 0 for x in priced)
    price = sum(x.amount for x in priced) / priced_litres if priced_litres else None
    c = compare(legs)
    used_km = sum(g["km"] for g in legs if g.get("actual") is not None)
    used = sum(g["actual"] for g in legs if g.get("actual") is not None)
    expected = [g["expected"] for g in legs if g.get("expected") is not None]
    note = ("fuel not tracked" if not t else "rough average (needs two full tanks)" if t.rough
            else "fuel left not known yet" if t.fuel_left is None else "")
    if c["over"]:
        note = (note + "; " if note else "") + f"used {c['pct']}% more than expected"
    return {"vehicle_no": vehicle.vehicle_no, "wheels": vehicle.wheels, "model": vehicle.model,
            "km": round(sum(g["km"] for g in legs if not g["approx"]), 1),
            "approx_km": round(sum(g["km"] for g in legs if g["approx"]), 1),
            "litres": litres, "rupees": rupees, "average": t.average if t else None, "rough": bool(t and t.rough),
            # Rs per km: fuel used on the trips with readings, at the bills' price per litre, over those km
            "per_km": round(used * price / used_km, 2) if used_km and price else None,
            "fuel_left": t.fuel_left if t else None, "tracked": t is not None, "expected_kmpl": vehicle.expected_kmpl,
            "expected_all": round(sum(expected), 2) if expected else None, "compare": c, "note": note}


def all_figures(vehicles, register, expenses, start=None, end=None, search: str = ""):
    """The Dashboard section and the report: every vehicle with trips or tracked fuel, the same figures for both."""
    inside = lambda day: (not start or day >= start) and (not end or day <= end)
    out, names = [], []
    for v in vehicles:
        t, legs, days, bills = figures(v, register, expenses)
        if not t and not legs:
            continue
        names.append(v.vehicle_no)
        typed = search.strip()
        if typed and plain(typed) not in plain(v.vehicle_no) and typed.lower() not in (v.model or "").lower():
            continue
        out.append({"row": vehicle_row(v, t, legs, days, bills, start, end), "track": t, "vehicle": v,
                    "legs": [g for g in legs if inside(g["trip"].date)],
                    "days": {d: x for d, x in days.items() if inside(d)}})
    out.sort(key=lambda f: -(f["row"]["km"] + f["row"]["approx_km"]))
    return out, names


@router.get("/summary")
def summary(start: dt.date | None = None, end: dt.date | None = None, vehicle: str = "",
            session: Session = Depends(get_session)):
    """The Dashboard section: every vehicle with trips or tracked fuel. Day by day and trips when one vehicle matches."""
    found, names = all_figures(session.exec(select(Vehicle).order_by(Vehicle.id)).all(), session.exec(select(VehicleUse)).all(),
                               session.exec(select(Expense)).all(), start, end, vehicle)
    rows = [f["row"] for f in found]
    one = found[0] if len(found) == 1 else None
    every_leg = [g for f in found for g in f["legs"]]
    expected = [r["expected_all"] for r in rows if r["expected_all"] is not None]
    totals = {"km": round(sum(r["km"] for r in rows), 1), "approx_km": round(sum(r["approx_km"] for r in rows), 1),
              "litres": round(sum(r["litres"] for r in rows), 2), "rupees": round(sum(r["rupees"] for r in rows), 2),
              "expected_all": round(sum(expected), 2) if expected else None, "compare": compare(every_leg)}
    return {"vehicles": rows, "names": names, "totals": totals,
            "days": [{"date": d.isoformat(), **x} for d, x in one["days"].items()] if one else [],
            "trips": [leg_row(g) for g in one["legs"]] if one else [],
            "vehicle": one["row"]["vehicle_no"] if one else None}


def leg_row(g) -> dict:
    """A trip of the comparison, as the screens and the report show it."""
    r = g["trip"]
    diff = round(g["actual"] - g["expected"], 2) if g.get("actual") is not None and g.get("expected") is not None else None
    return {"id": r.id, "date": r.date.isoformat(), "time": r.time_out.strftime("%I:%M %p") if r.time_out else "",
            "person": r.person_name, "opening_km": r.opening_km, "closing_km": r.closing_km, "km": g["km"],
            "approx": g.get("approx", False), "opening_fuel": g.get("opening"), "refuels": g.get("refuels", 0),
            "closing_fuel": g.get("closing"), "actual": g.get("actual"), "expected": g.get("expected"), "diff": diff,
            "pct": round(100 * diff / g["expected"]) if diff is not None and g["expected"] else None, "over": g.get("over", False)}


@router.get("/trips")
def trips_for(vehicle_no: str, date: dt.date, session: Session = Depends(get_session)):
    """For the Trip box of an expense: the vehicle's trips on that date and the day before."""
    vehicle = next((v for v in session.exec(select(Vehicle)).all() if v.vehicle_no == norm_vehicle(vehicle_no)), None)
    if not vehicle:
        return []
    rows = session.exec(select(VehicleUse).where(VehicleUse.vehicle_id == vehicle.id)).all()
    near = sorted((r for r in rows if date - dt.timedelta(days=1) <= r.date <= date), key=order)
    return [{"id": r.id, "label": trip_label(r), "date": r.date, "department": r.department} for r in near]


@router.get("/trip-totals")
def trip_totals(session: Session = Depends(get_session)):
    """For each trip with expenses: fuel litres, all expenses in rupees, how many, and a short label."""
    out = {}
    linked = session.exec(select(Expense).where(Expense.trip_id.is_not(None))).all()
    trips = {r.id: r for r in session.exec(select(VehicleUse)).all()}
    for x in linked:
        r = trips.get(x.trip_id)
        if not r:
            continue
        line = out.setdefault(r.id, {"litres": 0.0, "rupees": 0.0, "count": 0,
                                     "label": f"{r.date:%d-%m} · {r.person_name}"})
        line["litres"] = round(line["litres"] + (x.qty or 0 if x.category in FUEL else 0), 2)
        line["rupees"] = round(line["rupees"] + x.amount, 2)
        line["count"] += 1
    # used against expected, for the trips of vehicles whose fuel is tracked
    register = list(trips.values())
    expenses = session.exec(select(Expense)).all()
    for v in session.exec(select(Vehicle)).all():
        t = track(v, register, expenses)
        for g in (t.legs if t else []):
            r = g["trip"]
            line = out.setdefault(r.id, {"litres": 0.0, "rupees": 0.0, "count": 0, "label": f"{r.date:%d-%m} · {r.person_name}"})
            line.update({"actual": g.get("actual"), "expected": g.get("expected"), "over": g.get("over", False),
                         "expected_kmpl": v.expected_kmpl})
    return out
