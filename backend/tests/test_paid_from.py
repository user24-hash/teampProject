import io
import re
import sqlite3

import openpyxl
from sqlalchemy import create_engine

import db
from test_features import add, spend


def advance(client, amount=1000, **extra):
    return add(client, "money-entries", date="2026-12-01", kind="Advance", amount=amount, **extra)


def expenses(client, query=""):
    return client.get(f"/api/expenses?{query}").json()


def paid_by(client):
    return {x["amount"]: x["advance_id"] for x in expenses(client)}


def test_each_expense_goes_to_the_oldest_advance_that_covers_it(client):
    spend(client, 5)  # no advance entered yet
    assert paid_by(client) == {5: None}
    new = add(client, "money-entries", date="2026-12-03", kind="Advance", amount=1000)["id"]
    old = advance(client, 500)["id"]
    for amount in (400, 300, 100, 900):
        spend(client, amount)
    # 300 does not fit in the 100 left of the old one; 900 fits nowhere, so it takes the oldest with money.
    assert paid_by(client) == {5: None, 400: old, 300: new, 100: old, 900: new}
    assert sorted(x["amount"] for x in expenses(client, f"paid_from={old}")) == [100, 400]
    # Spending more than is in hand is saved. The balance moves only when a PO is made.
    money = client.get("/api/money/balance").json()
    assert (money["balance"], money["unbilled"]) == (1500, 1705)


def test_bad_choices_are_refused(client):
    money = advance(client)
    line = spend(client, 100)
    po = client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P1"}).json()
    body = {"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 1, "advance_id": po["id"]}
    assert client.post("/api/expenses", json=body).status_code == 409
    body |= {"advance_id": money["id"], "from_store": True}
    assert client.post("/api/expenses", json=body).status_code == 422


def test_advance_with_expenses_changed_or_deleted(client):
    first = advance(client)
    spend(client, 100)
    as_po = {"date": "2026-12-01", "kind": "PO", "amount": 1000}
    assert client.put(f"/api/money-entries/{first['id']}", json=as_po).status_code == 409
    second = advance(client)
    assert client.delete(f"/api/money-entries/{first['id']}").status_code == 204
    assert paid_by(client) == {100: second["id"]}
    assert client.delete(f"/api/money-entries/{second['id']}").status_code == 204
    assert paid_by(client) == {100: None}


def test_report_check_download_and_history(client):
    advance(client, 150, note="First")
    spend(client, 100)
    spend(client, 200)
    use, store, unset = client.get("/api/reports/advance-use").json()["tables"]
    assert use["rows"][0][2:] == [150, 2, 300, -150]
    assert store["rows"] == [] and unset["rows"] == []
    assert any("₹150 more is paid" in c[2] for c in client.get("/api/summary").json()["attention"])
    label = "Advance 01-12-2026 ₹150 First"
    sheet = openpyxl.load_workbook(io.BytesIO(client.get("/api/expenses/export.xlsx").content)).active
    row = dict(zip([c.value for c in sheet[1]], [c.value for c in sheet[2]]))
    assert row["Paid from advance"] == label


def test_older_database_gets_the_new_columns(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE expense (id INTEGER PRIMARY KEY, category VARCHAR, amount FLOAT)")
    old.execute("INSERT INTO expense (category, amount) VALUES ('Other', 5)")
    old.commit()
    old.close()
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(db, "engine", engine)
    db.init_db()
    db.init_db()  # running it twice is harmless
    engine.dispose()
    check = sqlite3.connect(path)
    assert check.execute("SELECT amount, advance_id, from_store, department FROM expense").fetchall() == [(5.0, None, 0, "")]
    check.close()


def test_po_number_is_given_automatically(client):
    def make(**extra):
        return client.post("/api/money/make-po", json={"expense_ids": [spend(client, 10)["id"]], **extra}).json()["po_no"]

    assert [make(), make(), make(po_no="556"), make()] == ["PO-001", "PO-002", "556", "PO-003"]
    body = {"date": "2026-12-01", "kind": "PO", "amount": 5}
    saved = client.post("/api/money-entries", json=body).json()
    assert saved["po_no"] == "PO-004"
    assert client.put(f"/api/money-entries/{saved['id']}", json=body).json()["po_no"] == "PO-004"
    assert advance(client)["po_no"] == ""


def test_older_register_lines_get_their_vehicle_type(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE vehicle (id INTEGER PRIMARY KEY, wheels VARCHAR)")
    old.execute("CREATE TABLE vehicle_register (id INTEGER PRIMARY KEY, vehicle_id INTEGER)")
    old.execute("INSERT INTO vehicle VALUES (1, '2W')")
    old.execute("INSERT INTO vehicle_register VALUES (1, 1)")
    old.commit()
    old.close()
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(db, "engine", engine)
    db.init_db()
    engine.dispose()
    check = sqlite3.connect(path)
    assert check.execute("SELECT wheels FROM vehicle_register").fetchall() == [("2W",)]
    check.close()
