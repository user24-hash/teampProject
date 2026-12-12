"""Driver attendance, marked by the office. One mark per driver per day."""
import datetime as dt
import threading
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

import pay
from db import get_session
from models import Attendance, Driver

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
# shortcut: one lock in one process (start.bat runs one). With several server processes, use an upsert.
_one_at_a_time = threading.Lock()


class Mark(BaseModel):
    date: dt.date
    driver_ids: list[int] = Field(min_length=1)
    status: Literal["Present", "Half day", "Leave", "Absent", ""]  # "" removes the mark


@router.post("/mark")
def mark(body: Mark, session: Session = Depends(get_session)):
    with _one_at_a_time:
        ids = set(body.driver_ids)
        if len(session.exec(select(Driver).where(Driver.id.in_(ids))).all()) != len(ids):
            raise HTTPException(404, "Some of these drivers no longer exist. Reload the page.")
        pay.check_attendance_open(session, ids, body.date)
        found = {a.driver_id: a for a in session.exec(select(Attendance).where(Attendance.date == body.date)).all()}
        for driver_id in ids:
            row = found.get(driver_id)
            if not body.status:
                if row:
                    session.delete(row)
            elif row:
                row.status = body.status
                session.add(row)
            else:
                session.add(Attendance(date=body.date, driver_id=driver_id, status=body.status))
        session.commit()
        return {"marked": len(ids)}
