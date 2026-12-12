"""Photos of the shop bills, one or more for each expense. Kept in the database, so its backup has them."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlmodel import Session, select

import history
import money
from db import get_session
from models import Bill, Expense

router = APIRouter(prefix="/api/bills", tags=["bills"])

MAX_BYTES = 2 * 1024 * 1024
MOST_PER_EXPENSE = 5
KINDS = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n"}


def _note(session: Session, expense: Expense, change: str):
    """Written to the history of the expense. The photo itself is not copied there."""
    connection = session.connection()
    history.record(connection, session.info.get("who", ""), "Edited", "Expense", expense.id,
                   history._title(connection, expense), change)


@router.get("")
def list_bills(session: Session = Depends(get_session)):
    rows = session.exec(select(Bill.id, Bill.expense_id).order_by(Bill.id)).all()
    return [{"id": i, "expense_id": expense_id} for i, expense_id in rows]


def _save(session: Session, expense_id: int, kind: str, data: bytes):
    with money.lock:  # the expense cannot be deleted, nor a sixth photo slip in, while this saves
        expense = session.get(Expense, expense_id)
        if expense is None:
            raise HTTPException(404, "This expense no longer exists. Reload the page.")
        if len(session.exec(select(Bill.id).where(Bill.expense_id == expense_id)).all()) >= MOST_PER_EXPENSE:
            raise HTTPException(409, f"An expense can have at most {MOST_PER_EXPENSE} bill photos.")
        bill = Bill(expense_id=expense_id, kind=kind, data=data)
        session.add(bill)
        _note(session, expense, "bill photo added")
        session.commit()
        return {"id": bill.id, "expense_id": expense_id}


@router.post("/{expense_id}", status_code=201)
async def add_bill(expense_id: int, request: Request, session: Session = Depends(get_session)):
    # A page from another website cannot send these content types here, so only our screens can upload.
    kind = request.headers.get("content-type", "")
    if kind not in KINDS:
        raise HTTPException(415, "Choose a JPG or PNG photo.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "The photo is larger than 2 MB.")
    if not data.startswith(KINDS[kind]):
        raise HTTPException(415, "This file is not a JPG or PNG photo.")
    return await run_in_threadpool(_save, session, expense_id, kind, bytes(data))


def _find(session: Session, bill_id: int) -> Bill:
    bill = session.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(404, "This bill photo no longer exists.")
    return bill


@router.get("/{bill_id}/image")
def show_bill(bill_id: int, session: Session = Depends(get_session)):
    bill = _find(session, bill_id)
    return Response(bill.data, media_type=bill.kind, headers={"X-Content-Type-Options": "nosniff"})


@router.delete("/{bill_id}", status_code=204)
def delete_bill(bill_id: int, session: Session = Depends(get_session)):
    with money.lock:
        bill = _find(session, bill_id)
        _note(session, session.get(Expense, bill.expense_id), "bill photo removed")
        session.delete(bill)
        session.commit()
