"""A vehicle or driver cannot be booked twice at the same time, nor while out with staff."""
import datetime as dt

from fastapi import HTTPException
from sqlmodel import Session, select

from models import DemoSession, Driver, GuestTrip, Vehicle, VehicleUse

SLOT = ("date", "time", "pickup_time", "start_time", "direction", "vehicle_id", "driver_id", "status")


def _time(row):
    return getattr(row, "time", None) or getattr(row, "pickup_time", None) or getattr(row, "start_time", None)


def moved(row, item) -> bool:
    """Whether an edit touches the booking. A remark can always be changed."""
    return any(getattr(row, f, None) != getattr(item, f, None) for f in SLOT)


def _what(row):
    return (f"the {row.direction.lower()} of {row.guest_name}" if isinstance(row, GuestTrip)
            else f"the demo at {row.location}")


def _taken(session: Session, item):
    """The vehicle and the driver of a booking or register line: (column, id, name to show)."""
    if item.vehicle_id:
        yield "vehicle_id", item.vehicle_id, session.get(Vehicle, item.vehicle_id).vehicle_no
    if item.driver_id:
        yield "driver_id", item.driver_id, session.get(Driver, item.driver_id).name


def check_given(session: Session, item, own_id: int = None):
    """A Vehicle Register line without a return time takes the vehicle and its driver. Refused if someone else
    has either, or either is booked on a day from the given date up to today. A finished line is only a record."""
    if item.time_in:
        return
    last = max(item.date, dt.date.today())
    for column, value, name in _taken(session, item):
        held = session.exec(select(VehicleUse).where(
            getattr(VehicleUse, column) == value, VehicleUse.time_in.is_(None), VehicleUse.id != own_id)).first()
        if held:
            raise HTTPException(409, f"Not saved: {name} is with {held.person_name} since {held.date:%d-%m-%Y}. "
                                     "Fill the return time on that line first.")
        for kind in (GuestTrip, DemoSession):
            booked = session.exec(select(kind).where(getattr(kind, column) == value, kind.status == "Pending",
                                                     kind.date >= item.date, kind.date <= last)).first()
            if booked:
                raise HTTPException(409, f"Not saved: {name} is booked on {booked.date:%d-%m-%Y} for {_what(booked)}.")


def check(session: Session, item, table, own_id: int = None):
    """Only pending bookings count. The same time clashes; a booking without a time clashes with the whole day.
    Two arrivals, or two departures, at the same time may share the car and driver."""
    if item.status != "Pending" or not item.date:
        return
    for column, value, name in _taken(session, item):
        out = session.exec(select(VehicleUse).where(
            getattr(VehicleUse, column) == value, VehicleUse.time_in.is_(None), VehicleUse.date <= item.date)).first()
        if out:
            raise HTTPException(409, f"Not saved: {name} is with {out.person_name} since {out.date:%d-%m-%Y}. "
                                     "Fill the return time in Vehicle Register first.")
    time = _time(item)
    for kind in (GuestTrip, DemoSession):
        for other in session.exec(select(kind).where(kind.date == item.date, kind.status == "Pending")).all():
            at = _time(other)
            if (kind is table and other.id == own_id) or (time and at and time != at):
                continue
            car = item.vehicle_id and other.vehicle_id == item.vehicle_id
            driver = item.driver_id and other.driver_id == item.driver_id
            if not (car or driver):
                continue
            direction = getattr(item, "direction", None)
            together = (time and at and direction and getattr(other, "direction", None) == direction
                        and (car or not (item.vehicle_id and other.vehicle_id))
                        and (driver or not (item.driver_id and other.driver_id)))
            if together:
                continue
            name = (session.get(Vehicle, item.vehicle_id).vehicle_no if car
                    else session.get(Driver, item.driver_id).name)
            when = f"at {at:%H:%M}" if at else "(no time set)"
            raise HTTPException(409, f"Not saved: {name} is already booked on {item.date:%d-%m-%Y} {when} for {_what(other)}.")
