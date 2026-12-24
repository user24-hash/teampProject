import datetime as dt
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import Request
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

DB_PATH = Path(os.environ.get("STH_DB") or Path(__file__).parent / "data" / "sth.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def _foreign_keys(conn, _record):
    # SQLite ignores foreign keys unless asked. This is what stops deleting a used vehicle or driver.
    conn.execute("PRAGMA foreign_keys=ON")


def backup(name=""):
    """A copy in data/backups, by default one a day. An existing copy is never overwritten."""
    if not DB_PATH.exists():
        return
    target = DB_PATH.parent / "backups" / f"{DB_PATH.stem}-{name or dt.date.today()}.db"
    if target.exists():
        return
    target.parent.mkdir(exist_ok=True)
    part = target.with_suffix(".part")  # a half-written copy must not look like a backup
    part.unlink(missing_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as source, closing(sqlite3.connect(part)) as copy:
        source.backup(copy)
    part.replace(target)


def ensure_categories(connection):
    """A new database gets the usual list. Later only the ones the app needs, or expenses use, are put back."""
    from models import CATEGORIES, FIXED_CATEGORIES, UNITS, ExpenseCategory

    table = ExpenseCategory.__table__
    have = {row.name for row in connection.execute(table.select())}
    used = [name for (name,) in connection.exec_driver_sql("SELECT DISTINCT category FROM expense")]
    for name in dict.fromkeys((FIXED_CATEGORIES if have else CATEGORIES) + used):
        if name not in have:
            connection.execute(table.insert().values(name=name, unit=UNITS.get(name, "" if name in FIXED_CATEGORIES else "Nos"), active=True))


def init_db():
    import models  # noqa: F401  registers the tables

    # shortcut: taken at start only; add a timer if the app is left running for days.
    backup()
    with engine.begin() as connection:
        have = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(driver)")}
    if have and "salary_from" not in have:
        backup("before-salary-upgrade")
    with engine.begin() as connection:
        new_master = not connection.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'department'").first()
    if new_master and have:
        backup("before-department-master")
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        have = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(expense)")}
        if "advance_id" not in have:
            connection.exec_driver_sql("ALTER TABLE expense ADD COLUMN advance_id INTEGER REFERENCES money_entry(id)")
        if "particulars" in have:  # the field was removed from Expenses; a copy is kept before the column goes
            backup("before-removing-particulars")
            # Nothing typed there is lost: it goes to the front of Remarks, as "particulars; remarks".
            connection.exec_driver_sql(
                "UPDATE expense SET remarks = CASE WHEN COALESCE(remarks, '') = '' THEN particulars "
                "ELSE particulars || '; ' || remarks END WHERE COALESCE(particulars, '') <> ''")
            connection.exec_driver_sql("ALTER TABLE expense DROP COLUMN particulars")
        if "bill_date" not in have:
            connection.exec_driver_sql("ALTER TABLE expense ADD COLUMN bill_date DATE")
        if "department" not in have:
            connection.exec_driver_sql("ALTER TABLE expense ADD COLUMN department VARCHAR NOT NULL DEFAULT ''")
        if "from_store" not in have:
            connection.exec_driver_sql("ALTER TABLE expense ADD COLUMN from_store BOOLEAN NOT NULL DEFAULT 0")
        if "full_tank" not in have:
            connection.exec_driver_sql("ALTER TABLE expense ADD COLUMN full_tank BOOLEAN NOT NULL DEFAULT 0")
        if "trip_id" not in have:
            connection.exec_driver_sql("ALTER TABLE expense ADD COLUMN trip_id INTEGER REFERENCES vehicle_register(id)")
        vehicle = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(vehicle)")}
        for column, kind in (("tank_litres", "FLOAT"), ("start_fuel", "FLOAT"), ("fuel_start_date", "DATE"),
                             ("expected_kmpl", "FLOAT"), ("no_fuel_tracking", "BOOLEAN NOT NULL DEFAULT 0"),
                             ("department", "VARCHAR NOT NULL DEFAULT ''"), ("rider_name", "VARCHAR NOT NULL DEFAULT ''"),
                             ("rider_phone", "VARCHAR NOT NULL DEFAULT ''")):
            if column not in vehicle:
                connection.exec_driver_sql(f"ALTER TABLE vehicle ADD COLUMN {column} {kind}")
        register = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(vehicle_register)")}
        for column in ("opening_km", "closing_km", "opening_fuel", "closing_fuel"):
            if column not in register:
                connection.exec_driver_sql(f"ALTER TABLE vehicle_register ADD COLUMN {column} FLOAT")
        if "salary_from" not in {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(driver)")}:
            connection.exec_driver_sql("ALTER TABLE driver ADD COLUMN salary_from DATE")
        if "wheels" not in {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(vehicle_register)")}:
            connection.exec_driver_sql("ALTER TABLE vehicle_register ADD COLUMN wheels VARCHAR NOT NULL DEFAULT ''")
            connection.exec_driver_sql("UPDATE vehicle_register SET wheels = "
                                       "COALESCE((SELECT wheels FROM vehicle WHERE vehicle.id = vehicle_id), '')")
        if "department" not in {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(vehicle_register)")}:
            connection.exec_driver_sql("ALTER TABLE vehicle_register ADD COLUMN department VARCHAR NOT NULL DEFAULT ''")
            connection.exec_driver_sql("UPDATE vehicle_register SET department = "
                                       "COALESCE((SELECT department FROM vehicle WHERE vehicle.id = vehicle_id), '')")
        if "driver_id" not in {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(vehicle_register)")}:
            connection.exec_driver_sql("ALTER TABLE vehicle_register ADD COLUMN driver_id INTEGER REFERENCES driver(id)")
        ensure_categories(connection)
        if new_master:
            fill_departments(connection)


def fill_departments(connection):
    """First start with the Department Master: it gets every department already typed (the Action plan
    first, then expenses; the first spelling wins), and other spellings of the same name take that one."""
    spelling = {}
    for table in ("action_plan", "expense"):
        for (name,) in connection.exec_driver_sql(f"SELECT department FROM {table} WHERE department <> '' ORDER BY id"):
            spelling.setdefault(" ".join(name.upper().split()), " ".join(name.split()))
    spelling.pop("", None)
    for name in spelling.values():
        connection.exec_driver_sql("INSERT INTO department (name, active) VALUES (?, 1)", (name,))
    for table in ("action_plan", "expense"):
        for row_id, name in connection.exec_driver_sql(f"SELECT id, department FROM {table} WHERE department <> ''").all():
            right = spelling.get(" ".join(name.upper().split()))
            if right and right != name:
                connection.exec_driver_sql(f"UPDATE {table} SET department = ? WHERE id = ?", (right, row_id))


def get_session(request: Request):
    with Session(engine) as session:
        session.info["who"] = request.client.host if request.client else ""  # for the history
        yield session
