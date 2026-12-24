"""Department Master: expenses and the Action plan pick from it; renames follow; the report tables."""
import datetime as dt
import io
import sqlite3

import openpyxl
from sqlmodel import create_engine

import db
from test_features import add, spend, tables
from test_import_button import filled, send


def master(client):
    return [(d["name"], d["active"]) for d in client.get("/api/departments").json()]


def test_department_is_optional_and_must_be_in_the_master(client):
    assert spend(client, 10)["department"] == ""
    add(client, "departments", name="  ACCOUNTS   DEPTT ")
    assert master(client) == [("ACCOUNTS DEPTT", True)]
    assert spend(client, 20, department="accounts deptt")["department"] == "ACCOUNTS DEPTT"  # the master's spelling
    bad = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 5, "department": "Kitchen"})
    assert bad.status_code == 422 and "not in the Department Master" in bad.text
    assert client.post("/api/action-plan", json={"department": "Kitchen"}).status_code == 422
    assert add(client, "action-plan", department="Accounts Deptt")["department"] == "ACCOUNTS DEPTT"
    assert client.post("/api/departments", json={"name": "accounts deptt"}).status_code == 409


def test_rename_moves_the_records_and_delete_needs_no_use(client):
    dept = add(client, "departments", name="Food")
    line = spend(client, 10, department="Food")
    plan = add(client, "action-plan", department="FOOD")
    assert client.put(f"/api/departments/{dept['id']}", json={"name": "Food Deptt", "active": True}).status_code == 200
    assert client.get("/api/expenses").json()[0]["department"] == "Food Deptt"
    assert client.get("/api/action-plan").json()[0]["department"] == "Food Deptt"
    gone = client.delete(f"/api/departments/{dept['id']}")
    assert gone.status_code == 409 and "1 expense line(s) and 1 Action plan row(s) (untick Active instead)" in gone.text
    client.delete(f"/api/expenses/{line['id']}")
    client.delete(f"/api/action-plan/{plan['id']}")
    assert client.delete(f"/api/departments/{dept['id']}").status_code == 204


def test_switched_off_department_stays_on_old_records_only(client):
    dept = add(client, "departments", name="IT")
    line = spend(client, 10, department="IT")
    client.put(f"/api/departments/{dept['id']}", json={"name": "IT", "active": False})
    body = {k: v for k, v in line.items() if k not in ("id", "po_id")} | {"amount": 12}
    assert client.put(f"/api/expenses/{line['id']}", json=body).status_code == 200  # keeps its department
    assert client.post("/api/expenses", json=body).status_code == 422  # but no new line takes it


def test_import_adds_new_departments_to_the_master(client):
    add(client, "departments", name="STORE & PURCHASE")
    data = filled(Action_Plan=[{"Department": "Kitchen", "Strength": 2}],
                  Expenses=[{"Date": "02-12-2026", "Header": "Diesel", "Quantity": 1, "Amount": 50, "Department": "store & purchase"},
                            {"Date": "02-12-2026", "Header": "Diesel", "Quantity": 1, "Amount": 60, "Department": "Kitchen"},
                            {"Date": "02-12-2026", "Header": "Diesel", "Quantity": 1, "Amount": 70}])
    result = send(client, data, save=True).json()
    assert result["saved"], result
    assert sorted(x["department"] for x in client.get("/api/expenses").json()) == ["", "Kitchen", "STORE & PURCHASE"]
    assert sorted(master(client)) == [("Kitchen", True), ("STORE & PURCHASE", True)]


def test_first_start_fills_the_master_from_the_old_records(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE action_plan (id INTEGER PRIMARY KEY, department VARCHAR)")
    old.execute("CREATE TABLE expense (id INTEGER PRIMARY KEY, category VARCHAR, amount FLOAT, department VARCHAR)")
    old.executemany("INSERT INTO action_plan (department) VALUES (?)", [("ACCOUNTS DEPTT",), ("Food  Deptt",)])
    old.executemany("INSERT INTO expense (category, amount, department) VALUES ('Other', 5, ?)",
                    [("accounts deptt",), ("Kitchen",), ("",), ("KITCHEN ",)])
    old.commit()
    old.close()
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(db, "engine", engine)
    db.init_db()
    with sqlite3.connect(path) as check:
        check.execute("DELETE FROM department WHERE name = 'Kitchen'")  # deleted by hand later: not filled again
    db.init_db()
    engine.dispose()
    check = sqlite3.connect(path)
    assert check.execute("SELECT name, active FROM department ORDER BY id").fetchall() == [
        ("ACCOUNTS DEPTT", 1), ("Food Deptt", 1)]
    assert [r[0] for r in check.execute("SELECT department FROM action_plan ORDER BY id")] == ["ACCOUNTS DEPTT", "Food Deptt"]
    assert [r[0] for r in check.execute("SELECT department FROM expense ORDER BY id")] == [
        "ACCOUNTS DEPTT", "Kitchen", "", "Kitchen"]
    check.close()


def test_spend_by_department_and_its_headers(client):
    add(client, "departments", name="IT")
    add(client, "departments", name="Food")
    spend(client, 100, department="IT")
    spend(client, 50, category="Parking", department="IT")
    spend(client, 25, category="Parking", department="it")
    spend(client, 300, department="Food")
    spend(client, 7)
    summary, detail = tables(client, "spend-by-department")
    assert summary["rows"] == [["Food", 1, 300], ["IT", 3, 175], ["(not entered)", 1, 7]]
    assert summary["total"] == ["Total", 5, 482]
    assert detail["rows"] == [["Food", "Diesel", 1, 300], ["IT", "Diesel", 1, 100], ["IT", "Parking", 2, 75],
                              ["(not entered)", "Diesel", 1, 7]]
    assert detail["total"] == ["Total", "", 5, 482]
    book = openpyxl.load_workbook(io.BytesIO(client.get("/api/reports/spend-by-department.xlsx").content))
    assert "Department" in [c.value for row in book.active.iter_rows(max_row=3) for c in row]
    assert tables(client, "expenses")[0]["columns"][-1] == "Department"


def test_each_trip_has_its_own_department(client):
    today = dt.date.today().isoformat()
    dept = add(client, "departments", name="Accounts Deptt")
    car = add(client, "vehicles", vehicle_no="MH21AA1001", wheels="4W", no_fuel_tracking=True)
    bike = add(client, "vehicles", vehicle_no="MH21AA1003", wheels="2W", no_fuel_tracking=True)
    trip = add(client, "vehicle-register", date=today, person_name="Asha", vehicle_id=car["id"], department="accounts  deptt",
               time_out="09:00:00", opening_km=100, closing_km=130)
    assert trip["department"] == "Accounts Deptt"  # the master's spelling
    bad = client.post("/api/vehicle-register", json={"date": today, "person_name": "B", "vehicle_id": car["id"],
                                                     "department": "Nowhere"})
    assert bad.status_code == 422 and "not in the Department Master" in bad.text
    add(client, "vehicle-register", date=today, person_name="Ravi", vehicle_id=bike["id"])  # no department: allowed
    assert client.get(f"/api/fuel/trips?vehicle_no=MH21AA1001&date={today}").json()[0]["department"] == "Accounts Deptt"
    client.put(f"/api/departments/{dept['id']}", json={"name": "ACCOUNTS", "active": True})
    assert next(t for t in client.get("/api/vehicle-register").json() if t["id"] == trip["id"])["department"] == "ACCOUNTS"  # renames follow
    gone = client.delete(f"/api/departments/{dept['id']}")
    assert gone.status_code == 409 and "1 Vehicle Register trip(s)" in gone.text
    rows = client.get("/api/summary").json()["vehicle_day"]["departments"]
    assert rows == [["ACCOUNTS", 1, 0, 1, 30], ["(not entered)", 0, 1, 1, 0]]


def test_old_trips_take_their_vehicles_department_once(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE vehicle (id INTEGER PRIMARY KEY, wheels VARCHAR, vehicle_no VARCHAR, department VARCHAR)")
    old.execute("CREATE TABLE vehicle_register (id INTEGER PRIMARY KEY, date DATE, person_name VARCHAR, vehicle_id INTEGER)")
    old.executemany("INSERT INTO vehicle (wheels, vehicle_no, department) VALUES (?, ?, ?)",
                    [("4W", "MH21AA1", "Stores"), ("2W", "MH21AA2", "")])
    old.executemany("INSERT INTO vehicle_register (date, person_name, vehicle_id) VALUES ('2026-12-01', 'A', ?)", [(1,), (2,)])
    old.commit()
    old.close()
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(db, "engine", engine)
    db.init_db()
    with sqlite3.connect(path) as check:
        check.execute("UPDATE vehicle_register SET department = 'Garden' WHERE id = 1")  # changed by hand later
    db.init_db()  # not filled again
    engine.dispose()
    check = sqlite3.connect(path)
    assert [r[0] for r in check.execute("SELECT department FROM vehicle_register ORDER BY id")] == ["Garden", ""]
    check.close()


def test_import_leaves_an_expense_without_department_blank(client):
    data = filled(Vehicles=[{"Type": "2W", "Vehicle no.": "MH21AA2001"}],
                  Expenses=[{"Date": "02-12-2026", "Header": "Parking", "Amount": 20, "Vehicle no.": "MH21AA2001"},
                            {"Date": "02-12-2026", "Header": "Parking", "Amount": 30, "Vehicle no.": "MH21AA2001",
                             "Department": "Garden"}])
    result = send(client, data, save=True).json()
    assert result["saved"], result
    assert sorted(x["department"] for x in client.get("/api/expenses").json()) == ["", "Garden"]


def test_a_2w_has_a_typed_name_and_a_4w_a_driver(client):
    driver = add(client, "drivers", name="Navin")
    bike = add(client, "vehicles", vehicle_no="MH21AA4001", wheels="2W", rider_name="  Ravi   Patil ", driver_id=driver["id"],
                rider_phone="9876543210")
    assert (bike["rider_name"], bike["rider_phone"], bike["driver_id"]) == ("Ravi Patil", "9876543210", None)
    assert {"name": "Ravi Patil", "phone": "9876543210"} in client.get("/api/contacts").json()  # its number fills in next time
    car = add(client, "vehicles", vehicle_no="MH21AA4002", wheels="4W", rider_name="Someone", driver_id=driver["id"],
               rider_phone="9999999999")
    assert (car["rider_name"], car["rider_phone"], car["driver_id"]) == ("", "", driver["id"])
    body = {k: v for k, v in bike.items() if k != "id"} | {"wheels": "4W"}
    assert client.put(f"/api/vehicles/{bike['id']}", json=body).json()["rider_name"] == ""  # now a 4W: the name goes
    rows = {r[1]: r for r in tables(client, "vehicle-master")[0]["rows"]}
    assert rows["MH21AA4002"][4] == "Navin"
