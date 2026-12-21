from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

import attendance
import bills
import contacts
import fuel
import history
import import_template
import money
import pay
import reports
from crud import make_crud_router
from db import get_session, init_db
from models import TABLES, ExpenseCategory


@asynccontextmanager
async def lifespan(_app):
    init_db()
    yield


# No CORS on purpose: the screens are served from this same address.
app = FastAPI(title="STH logistics", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)  # quicker over office Wi-Fi

for name, (base, table, date_field) in TABLES.items():
    app.include_router(make_crud_router(name, base, table, date_field))
app.include_router(money.router)
app.include_router(pay.router)
app.include_router(bills.router)
app.include_router(contacts.router)
app.include_router(fuel.router)
app.include_router(history.router)
app.include_router(attendance.router)
app.include_router(reports.router)
app.include_router(import_template.router)


@app.get("/api/categories")
def categories(session: Session = Depends(get_session)):
    return [c.name for c in session.exec(select(ExpenseCategory).order_by(ExpenseCategory.id)).all()]


dist = Path(__file__).parent.parent / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="screens")
