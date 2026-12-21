"""Server cases from docs/test-suite.md that had no test. The ID in each name is the case in that file."""
import datetime as dt
import io
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import openpyxl
import pytest
from sqlmodel import Session, SQLModel

import db
from test_features import add, spend, tables
from test_import import WORKBOOK
from test_import_button import empty, filled, good, send

TODAY = dt.date.today()


def day(offset):
    return (TODAY + dt.timedelta(days=offset)).isoformat()


def get(client, path):
    return client.get("/api/" + path).json()


def fresh(client):
    SQLModel.metadata.drop_all(db.engine)
    db.init_db()


def advance(client, amount, **extra):
    return add(client, "money-entries", date="2026-12-01", kind="Advance", amount=amount, **extra)


def at_once(*calls):
    gate = threading.Barrier(len(calls))

    def go(call):
        gate.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(go, calls))


# ---------- backups ----------

def test_BAK_01_start_makes_a_copy_that_opens(client, tmp_path, monkeypatch):
    from sqlalchemy import create_engine

    path = tmp_path / "live.db"
    engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    with engine.begin() as c:
        for name in ("A", "B"):
            c.exec_driver_sql("INSERT INTO driver (name, phone, kind, pay_basis, remarks, active) "
                              f"VALUES ('{name}', '', 'Regular', 'Month', '', 1)")
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(db, "engine", engine)
    db.init_db()
    copy = tmp_path / "backups" / f"live-{TODAY}.db"
    first = copy.stat().st_mtime_ns
    db.init_db()
    assert copy.stat().st_mtime_ns == first and not list(copy.parent.glob("*.part"))
    with sqlite3.connect(copy) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert c.execute("SELECT count(*) FROM driver").fetchone()[0] == 2
    engine.dispose()


@pytest.mark.skipif(not WORKBOOK.exists(), reason="real workbook not present")
@pytest.mark.parametrize("broken", [False, True])
def test_BAK_03_reset_keeps_a_copy_first(client, tmp_path, broken):
    from import_excel import ImportStop, import_workbook

    add(client, "drivers", name="Already here")
    backups = db.DB_PATH.parent / "backups"
    before = set(backups.glob("*before-reset*"))
    for old in before:  # two runs in the same second would reuse the name
        old.unlink()
    if broken:
        book = openpyxl.load_workbook(WORKBOOK, data_only=True)
        next(ws for ws in book.worksheets if ws.title.strip() == "ADVANCE DETAILS")["G8"] = 999
        path = tmp_path / "broken.xlsx"
        book.save(path)
        with pytest.raises(ImportStop):
            import_workbook(path, reset=True)
        assert [d["name"] for d in get(client, "drivers")] == ["Already here"]
    else:
        import_workbook(WORKBOOK, reset=True)
        assert get(client, "money/balance")["balance"] == 114961
    copies = list(backups.glob("*before-reset*"))
    assert len(copies) == 1
    with sqlite3.connect(copies[0]) as c:
        assert c.execute("SELECT name FROM driver").fetchall() == [("Already here",)]


# ---------- two people at the same moment ----------

def test_IMP_09_two_imports_at_once(client):
    data = filled(**good())
    for _ in range(5):
        fresh(client)
        codes = sorted(r.status_code for r in at_once(*[lambda: send(client, data, save=True)] * 2))
        assert codes == [200, 409]
        assert len(get(client, "expenses")) == 3 and len(get(client, "drivers")) == 1


def test_CONC_03_two_make_po_sharing_a_line(client):
    for _ in range(10):
        fresh(client)
        advance(client, 1000)
        a, b, c = (spend(client, n)["id"] for n in (100, 200, 300))
        make = lambda ids, no: lambda: client.post("/api/money/make-po", json={"expense_ids": ids, "po_no": no})
        codes = sorted(r.status_code for r in at_once(make([a, b], "A"), make([b, c], "B")))
        assert codes == [201, 409]
        assert len([e for e in get(client, "money-entries") if e["kind"] == "PO"]) == 1
        assert sum(not x["po_id"] for x in get(client, "expenses")) == 1
        billed = sum(e["amount"] for e in get(client, "money-entries") if e["kind"] == "PO")
        assert get(client, "money/balance")["balance"] == 1000 - billed


def test_CONC_05_edit_left_open_while_a_po_is_made(client):
    line = spend(client, 100)
    open_form = get(client, "expenses")[0]
    client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P-1"})
    body = {**open_form, "remarks": "late"}
    response = client.put(f"/api/expenses/{line['id']}?rev={open_form['rev']}", json=body)
    assert response.status_code == 409 and "Someone else changed" in response.json()["detail"]
    after = get(client, "expenses")[0]
    assert after["po_id"] and after["remarks"] == ""


# ---------- safety and bad input ----------

def test_BAD_07_another_website_cannot_add(client):
    for headers in ({"Content-Type": "text/plain"}, {}):
        assert client.post("/api/drivers", content=b'{"name":"X"}', headers=headers).status_code >= 400
    assert get(client, "drivers") == []
    options = client.options("/api/drivers", headers={"Origin": "http://other.example",
                                                      "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in options.headers


def test_BAD_02_fields_that_only_look_filled(client):
    for resource, data in (("trips", {"direction": "Arrival", "guest_name": "   "}),
                           ("vehicles", {"vehicle_no": "--"}),
                           ("money-entries", {"date": "2026-12-01", "kind": "Advance", "amount": 0})):
        assert client.post(f"/api/{resource}", json=data).status_code == 422, resource


def test_BAD_05_huge_number_gets_a_message(client):
    from fastapi.testclient import TestClient

    from main import app

    quiet = TestClient(app, raise_server_exceptions=False)
    response = quiet.post("/api/trips", json={"direction": "Arrival", "guest_name": "G", "guest_count": 10**20})
    assert 400 <= response.status_code < 500


def test_BAD_05_huge_number_in_an_import_file(client):
    result = send(client, filled(Arrivals=[{"Guest name": "G", "Guests": 10**20}]), save=True).json()
    assert not result["saved"] and "Arrivals, row 2: Guests:" in result["errors"][0] and empty(client)


# ---------- money ----------

def test_MON_04_po_typed_without_lines(client):
    add(client, "money-entries", date=day(-1), kind="Advance", amount=10000)
    po = add(client, "money-entries", date=day(-1), kind="PO", amount=400, po_no="OLD-1")
    spend(client, 100, day=day(0), category="Other")
    assert get(client, "money/balance")["balance"] == 9600
    chart = dict(get(client, "summary")["spend"]["by_category"])
    assert chart == {"PO without detail": 400, "Other": 100}
    by_day = tables(client, "money-by-day")[0]
    column = by_day["columns"].index("PO without detail")
    assert by_day["rows"][0][column] == 400
    body = {"date": day(-1), "kind": "PO", "amount": 450, "po_no": "OLD-1"}
    assert client.put(f"/api/money-entries/{po['id']}", json=body).status_code == 200
    assert get(client, "money/balance")["balance"] == 9550
    assert client.put(f"/api/money-entries/{po['id']}", json={**body, "kind": "Advance"}).status_code == 200
    assert get(client, "money/balance")["balance"] == 10450


# ---------- records ----------

def test_VEH_05_rename_to_a_number_that_exists(client):
    first = add(client, "vehicles", vehicle_no="MH21AA0001")
    add(client, "vehicles", vehicle_no="MH21AA0002")
    spend(client, 10, vehicle_no="MH21AA0001")
    before = len(get(client, "history"))
    response = client.put(f"/api/vehicles/{first['id']}", json={"vehicle_no": "mh21 aa 0002"})
    assert response.status_code == 409 and "already exists" in response.json()["detail"]
    assert get(client, "expenses")[0]["vehicle_no"] == "MH21AA0001" and len(get(client, "history")) == before


def test_DRV_03_cannot_delete_messages(client):
    driver = add(client, "drivers", name="A")
    add(client, "vehicles", vehicle_no="MH1", driver_id=driver["id"])
    add(client, "trips", direction="Arrival", guest_name="G", driver_id=driver["id"])
    assert client.delete(f"/api/drivers/{driver['id']}").json()["detail"] == (
        "Cannot delete: it is used in 1 guest trip(s) and 1 vehicle(s).")
    marked = add(client, "drivers", name="B")
    client.post("/api/attendance/mark", json={"date": day(0), "driver_ids": [marked["id"]], "status": "Present"})
    assert client.delete(f"/api/drivers/{marked['id']}").json()["detail"] == (
        "Cannot delete: it is used in 1 attendance day(s) (untick Active instead).")


def test_DRV_04_inactive_driver_leaves_the_attendance_report(client):
    add(client, "drivers", name="A")
    add(client, "drivers", name="B", active=False)
    names = str(tables(client, "attendance"))
    assert "'A'" in names and "'B'" not in names


def test_PLAN_03_duplicate_location(client):
    add(client, "stay-locations", name="Ashram")
    again = client.post("/api/stay-locations", json={"name": "Ashram"})
    assert again.status_code == 409 and "already exists" in again.json()["detail"]
    assert client.post("/api/stay-locations", json={"name": "ashram"}).status_code == 201


# ---------- dashboard and reports ----------

def test_DASH_03_work_lines_in_order(client):
    car = add(client, "vehicles", vehicle_no="MH1")
    add(client, "trips", direction="Arrival", guest_name="Old One", date=day(-2), vehicle_id=car["id"])
    add(client, "trips", direction="Arrival", guest_name="No Date")
    add(client, "trips", direction="Departure", guest_name="Today Dep", date=day(0), vehicle_id=car["id"])
    spend(client, 100, category="Other")
    spend(client, 50, category="Other", from_store=True)
    work = [(w["label"], w["count"], w["amount"], w["page"]) for w in get(client, "summary")["work"]]
    assert work == [
        ("Today's departures", 1, None, "departures"), ("Close old arrivals", 1, None, "arrivals"),
        ("Assign car: arrivals", 1, None, "arrivals"), ("Add date: arrivals", 1, None, "arrivals"),
        ("Create PO request", 2, 150, "expenses")]


def test_DASH_06_cancelled_trip_frees_the_car(client):
    one, two = (add(client, "vehicles", vehicle_no=n)["id"] for n in ("MH1", "MH2"))
    add(client, "trips", direction="Arrival", guest_name="G1", date="2026-12-21", vehicle_id=one, status="Done")
    add(client, "trips", direction="Departure", guest_name="G2", date="2026-12-21", vehicle_id=two, status="Cancelled")
    info = get(client, "summary?day=2026-12-21")["vehicle_day"]
    row = info["rows"][0]
    assert (row["total"], row["guests"], row["free"]) == (2, 1, 1)
    assert [t["guest"] for t in info["trips"]] == ["G1"]


def test_REP_14_daily_needs(client):
    car = add(client, "vehicles", vehicle_no="MH1")
    add(client, "trips", direction="Arrival", guest_name="a", date=day(1), guest_count=2)
    add(client, "trips", direction="Arrival", guest_name="b", date=day(1), guest_count=5, status="Cancelled")
    add(client, "trips", direction="Departure", guest_name="c", date=day(2), vehicle_id=car["id"])
    add(client, "departments", name="Kitchen")
    add(client, "action-plan", department="Kitchen", strength=4, from_date=day(1), to_date=day(1), four_wh=1)
    table = tables(client, "daily-needs", f"start={day(-5)}")[0]
    assert table["rows"] == [[day(0), 0, 0, 0, 0, 0, 0, 0, 0, 0], [day(1), 1, 2, 0, 0, 1, 4, 0, 1, 0],
                             [day(2), 0, 0, 1, 1, 0, 0, 0, 0, 0]]


def test_REP_16_advance_use_ignores_dates_for_used_and_left(client):
    money = advance(client, 1000, note="A1")
    spend(client, 100, day="2026-12-02", category="Other", advance_id=money["id"])
    spend(client, 200, day="2026-12-05", category="Other", advance_id=money["id"])
    spend(client, 50, day="2026-12-05", category="Other", from_store=True)
    spend(client, 70, day="2026-12-06", category="Other")
    use, store, unset = tables(client, "advance-use", "start=2026-12-05&end=2026-12-05")
    assert use["rows"] == [["2026-12-01", "A1", 1000, 3, 370, 630]]  # the 70 was counted by itself
    assert len(store["rows"]) == 1 and unset["rows"] == []


# ---------- downloads and history ----------

def history_sheet(client):
    add(client, "drivers", name="A")
    book = openpyxl.load_workbook(io.BytesIO(client.get("/api/export.xlsx").content))
    head = [c.value for c in book["history"][1]]
    return {h: c for h, c in zip(head, book["history"][2])}


def test_D12_history_values_are_under_their_headings(client):
    row = history_sheet(client)
    assert (row["Action"].value, row["What"].value, row["Title"].value) == ("Added", "Driver", "A")


def test_XLS_05_history_time_is_visible_in_all_data(client):
    times = [c for c in history_sheet(client).values() if isinstance(c.value, dt.datetime)]
    assert times and "h" in times[0].number_format.lower()


def test_XLS_02_list_file_names(client):
    for name in ("expenses", "money-entries", "action-plan", "stay-locations"):
        header = client.get(f"/api/{name}/export.xlsx").headers["content-disposition"]
        assert f'filename="{name}-{TODAY}.xlsx"' in header


def test_HIST_07_08_history_of_imported_and_bulk_changes(client):
    send(client, filled(**good()), save=True)
    driver = get(client, "drivers")[0]
    assert get(client, f"history?resource=drivers&record_id={driver['id']}") == []
    ids = [x["id"] for x in get(client, "expenses") if not x["po_id"]][:2]
    assert ids
    assert client.post("/api/money/make-po", json={"expense_ids": ids, "po_no": "H-1"}).status_code == 201
    client.post("/api/attendance/mark", json={"date": day(0), "driver_ids": [driver["id"]], "status": "Present"})
    lines = get(client, "history")
    assert sum(x["changes"] == "PO: (empty) → H-1" for x in lines) == len(ids)
    assert any(x["what"] == "Attendance" and x["action"] == "Added" for x in lines)


# ---------- import ----------

def ok(client, **rows):
    result = send(client, filled(**rows), save=True).json()
    assert result["saved"], result["errors"]
    return result


def test_IMP_12_blank_cells_get_defaults(client):
    ok(client, Drivers=[{"Name": "Only Name"}], Arrivals=[{"Guest name": "Plain"}],
       Advances_and_POs=[{"Date": "01-12-2026", "Type": "Advance", "Amount": 100}],
       Expenses=[{"Date": "02-12-2026", "Header": "Other", "Amount": 10}])
    d, t, x = get(client, "drivers")[0], get(client, "trips")[0], get(client, "expenses")[0]
    assert (d["kind"], d["pay_basis"], d["active"]) == ("Regular", "Month", True)
    assert (t["status"], t["needs_car"], t["guest_count"], t["date"]) == ("Pending", True, 1, None)
    assert (x["wheels"], x["advance_id"], x["from_store"], x["po_id"]) == ("", None, False, None)


def test_IMP_13_date_time_and_yes_no_spellings(client):
    rows = [{"Guest name": str(i), "Arrival date": d, "Time": "9:05", "Car needed": "NO"}
            for i, d in enumerate(["5/12/2026", "05.12.2026", "2026-12-05", dt.date(2026, 12, 5)])]
    ok(client, Arrivals=rows)
    trips = get(client, "trips")
    assert {(t["date"], t["time"], t["needs_car"]) for t in trips} == {("2026-12-05", "09:05:00", False)}
    fresh(client)
    errors = send(client, filled(Arrivals=[{"Guest name": "a", "Arrival date": "5-12-26"},
                                           {"Guest name": "b", "Time": "24:00"},
                                           {"Guest name": "c", "Car needed": "Y"}]), save=True).json()["errors"]
    assert len(errors) == 3 and "'5-12-26' is not a date" in errors[0] and "Yes or No" in errors[2]


def test_IMP_14_headings_and_sheets(client):
    book = openpyxl.load_workbook(io.BytesIO(filled(Drivers=[{"Name": "A"}])))
    book["Drivers"]["B1"] = "name"
    book.create_sheet("Notes")
    out = io.BytesIO()
    book.save(out)
    errors = send(client, out.getvalue()).json()["errors"]
    assert errors == ["Drivers: heading 'name' is there twice."]
    book["Drivers"]["B1"] = "Contact no."
    book["Drivers"]["I2"] = "stray"
    book["Drivers"].title = "temp"  # openpyxl numbers a rename that differs only in capitals
    book["temp"].title = "DRIVERS"
    out = io.BytesIO()
    book.save(out)
    assert send(client, out.getvalue()).json()["errors"] == ["Drivers, row 2: column I has a value but no heading."]


def test_IMP_15_17_negative_balance_and_po_numbers(client):
    result = ok(client, Advances_and_POs=[{"Date": "01-12-2026", "Type": "Advance", "Amount": 1000},
                                          {"Date": "01-12-2026", "Type": "PO", "Amount": 1600, "PO no.": "NOLINES"}],
                Expenses=[{"Date": "02-12-2026", "Header": "Other", "Amount": 1500}])
    assert result["notes"] == ["The balance in hand will be below zero (-600.00)."]
    fresh(client)
    two = [{"Date": "01-12-2026", "Type": "PO", "Amount": 5, "PO no.": n} for n in ("P-1", "p-1")]
    errors = send(client, filled(Advances_and_POs=two, Expenses=[
        {"Date": "02-12-2026", "Header": "Other", "Amount": 5, "PO no.": "P-1"}])).json()["errors"]
    assert "must match exactly one PO" in errors[0]


def test_IMP_19_all_data_download_cannot_be_imported(client):
    add(client, "drivers", name="A")
    data = client.get("/api/export.xlsx").content
    fresh(client)
    result = send(client, data, save=True).json()
    assert not result["saved"] and any("'trips' is not part" in e for e in result["errors"]) and empty(client)


def test_blank_format_date_columns_are_text():
    from import_template import SHEETS, blank_format
    from openpyxl.utils import get_column_letter

    book = openpyxl.load_workbook(io.BytesIO(blank_format()))
    for name, (_, _table, _fixed, columns) in SHEETS.items():
        for number, column in enumerate(columns, start=1):
            if column["kind"] == "date":
                assert book[name].column_dimensions[get_column_letter(number)].number_format == "@", (name, number)
