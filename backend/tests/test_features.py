"""Every report, the summary, money rules and awkward input, checked with known figures."""
import datetime as dt
import io

import openpyxl
import pytest


def add(client, resource, **data):
    response = client.post(f"/api/{resource}", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def spend(client, amount, day="2026-12-01", category="Diesel", **extra):
    if category in ("Diesel", "Petrol", "CNG"):
        extra.setdefault("qty", 1)  # a fuel bill has its litres
    return add(client, "expenses", date=day, category=category, amount=amount, **extra)


def tables(client, name, query=""):
    response = client.get(f"/api/reports/{name}?{query}")
    assert response.status_code == 200, response.text
    return response.json()["tables"]


@pytest.fixture
def world(client):
    """A small, known set of data."""
    driver = add(client, "drivers", name="Raju", phone="9000000001", salary=22000, kind="New")
    car = add(client, "vehicles", wheels="4W", vehicle_no="MH21AA0001", model="Innova", driver_id=driver["id"])
    add(client, "vehicles", wheels="2W", vehicle_no="MH21BB0002", model="Activa")
    add(client, "money-entries", date="2026-12-01", kind="Advance", amount=10000, note="first")
    add(client, "money-entries", date="2026-12-01", kind="PO", amount=500, po_no="OLD")
    spend(client, 1000, vehicle_no="MH21AA0001", qty=10, paid_to="Raju")
    spend(client, 300, day="2026-12-02", category="Petrol", vehicle_no="MH99ZZ9999", qty=3, paid_to="Sham")
    spend(client, 800, day="2026-12-02", category="Driver Salary", paid_to="raju")
    spend(client, 200, day="2026-12-03", category="Repair & Maint", vehicle_no="MH21AA0001", paid_to="Sham",
          phone="9000000002")
    add(client, "trips", direction="Arrival", guest_name="A Guest", date="2026-12-20", guest_count=2,
        vehicle_id=car["id"], driver_id=driver["id"], status="Done")
    add(client, "trips", direction="Departure", guest_name="B Guest", date="2026-12-22")
    return client


# ---------- every report, with known figures ----------

def test_advances_and_pos(world):
    advances, pos = tables(world, "advances-pos")
    assert advances["total"][1] == 10000
    assert pos["rows"] == [["2026-12-01", "OLD", 500.0, 0, ""]]


def test_money_by_day_runs_the_balance(world):
    table = tables(world, "money-by-day")[0]
    assert [row[-1] for row in table["rows"]] == [9500, 9500, 9500]  # closing balance per day: only the PO takes money off
    only = tables(world, "money-by-day", "start=2026-12-02&end=2026-12-02")[0]["rows"]
    assert only[0][1] == 9500 and only[0][-1] == 9500  # opening carries over from before the filter


def test_po_not_generated_follows_dates(world):
    assert tables(world, "po-not-generated")[0]["total"][4] == 2300
    assert tables(world, "po-not-generated", "start=2026-12-03")[0]["total"][4] == 200


def test_expenses_report(world):
    all_lines, by_day = tables(world, "expenses")
    assert len(all_lines["rows"]) == 4
    assert by_day["total"][-3:] == [2300, 13, 0]  # money, litres, kg


def test_fuel_by_vehicle(world):
    rows = {r[0]: r for r in tables(world, "fuel-vehicle")[0]["rows"]}
    car = rows["MH21AA0001"]
    assert car[1:5] == ["Innova", "Raju", 10, 1000] and car[9:12] == [200, 1200, 2]
    assert rows["No vehicle"][-2] == 800


def test_spend_by_person_ignores_letter_case(world):
    rows = {r[0].lower(): r for r in tables(world, "spend-by-person")[0]["rows"]}
    assert rows["raju"][2:] == [2, 1800]
    assert rows["sham"][1:] == ["9000000002", 2, 500]


def test_personal_vehicles(world):
    rows = {r[0]: r for r in tables(world, "personal-vehicles")[0]["rows"]}
    assert set(rows) == {"MH99ZZ9999", "No vehicle"}
    assert rows["MH99ZZ9999"][1] == "Not in Vehicle Master"


def test_vehicle_master_report(world):
    vehicles, by_model = tables(world, "vehicle-master")
    first = vehicles["rows"][0]
    assert first == ["4W", "MH21AA0001", "Innova", "", "Raju", 1, 1200]
    assert by_model["total"][2] == 2


def test_drivers_report_shows_paid_so_far(world):
    row = tables(world, "drivers")[0]["rows"][0]
    assert row[0] == "Raju" and row[4] == 22000 and row[7] == 800


def test_guests_report(world):
    arrivals, departures = tables(world, "guests")
    assert arrivals["rows"][0][3:10] == ["A Guest", 2, "", "", "MH21AA0001", "Raju", "Done"]
    assert departures["rows"][0][3] == "B Guest"
    assert tables(world, "guests", "start=2026-12-21")[0]["rows"] == []


def test_teams_report(client):
    add(client, "vehicles", wheels="2W", vehicle_no="MH1")
    add(client, "stay-locations", name="Vasanti", capacity=60)
    add(client, "departments", name="Ground")
    add(client, "action-plan", department="Ground", strength=10, from_location="VASANTI", two_wh=3, bus=1)
    teams, need, capacity = tables(client, "teams")
    assert teams["total"][3] == 10
    assert need["rows"] == [["2 Wheelers", 3, 1, -2], ["4 Wheelers", 0, 0, 0], ["Buses", 1, "Arrange separately", ""]]
    assert capacity["rows"][0][1:4] == [60, 10, 50]


def test_checks_flag_unknown_vehicle_but_not_personal_ones(client):
    add(client, "money-entries", date="2026-12-01", kind="Advance", amount=1000)
    spend(client, 10, vehicle_no="MH99ZZ9999")
    spend(client, 10, vehicle_no="MH21BV9234")  # a known volunteer's own vehicle
    found = " ".join(r[2] for r in tables(client, "checks")[0]["rows"])
    assert "MH99ZZ9999" in found and "MH21BV9234" not in found


def test_unknown_report_is_404(client):
    assert client.get("/api/reports/nothing").status_code == 404
    assert client.get("/api/reports/nothing.xlsx").status_code == 404
    assert client.get("/api/reports/expenses?start=notadate").status_code == 422


def test_report_excel_matches_the_screen(world):
    content = world.get("/api/reports/spend-by-person.xlsx").content
    rows = list(openpyxl.load_workbook(io.BytesIO(content)).active.values)
    shown = tables(world, "spend-by-person")[0]
    assert len(rows) == 1 + len(shown["rows"]) + 1
    assert rows[-1][-1] == shown["total"][-1]
    full = openpyxl.load_workbook(io.BytesIO(world.get("/api/reports/full.xlsx").content))
    assert len(full.sheetnames) == 30


def test_backup_has_every_table_and_row(world):
    book = openpyxl.load_workbook(io.BytesIO(world.get("/api/export.xlsx").content))
    assert book.sheetnames == ["vehicles", "drivers", "trips", "expenses", "money-entries", "action-plan",
                               "stay-locations", "attendance", "vehicle-register", "demo-sessions", "expense-categories", "departments", "hires", "history"]
    assert book["expenses"].max_row == 5


# ---------- summary ----------

def test_summary_figures(client):
    today = dt.date.today()
    yesterday = (today - dt.timedelta(days=1)).isoformat()
    add(client, "money-entries", date=yesterday, kind="Advance", amount=1000)
    spend(client, 100, day=yesterday)
    spend(client, 300, day=today.isoformat())
    money = client.get("/api/summary").json()["money"]
    assert (money["spent_today"], money["average_per_day"], money["balance"]) == (300, 200, 1000)
    assert money["runs_out_on"] == (today + dt.timedelta(days=5)).isoformat()


def test_summary_only_shows_the_next_48_hours(client):
    now = dt.datetime.now()
    for hours, name, status in [(2, "soon", "Pending"), (-2, "gone", "Pending"), (80, "later", "Pending"),
                                (3, "done", "Done")]:
        when = now + dt.timedelta(hours=hours)
        add(client, "trips", direction="Arrival", guest_name=name, date=when.date().isoformat(),
            time=when.strftime("%H:%M"), status=status)
    assert [t["guest"] for t in client.get("/api/summary").json()["arrivals"]] == ["soon"]


def test_summary_survives_a_tiny_daily_spend(client):
    add(client, "money-entries", date="2026-01-01", kind="Advance", amount=10_000_000)
    spend(client, 1, day="2025-01-01")
    response = client.get("/api/summary")
    assert response.status_code == 200
    assert response.json()["money"]["runs_out_on"] is None


# ---------- money rules ----------

def test_make_po_refuses_bad_requests(client):
    line = spend(client, 50)
    zero = spend(client, 0)
    make = lambda **body: client.post("/api/money/make-po", json=body).status_code
    assert make(expense_ids=[], po_no="P") == 422
    assert make(expense_ids=[line["id"], 9999], po_no="P") == 404
    assert make(expense_ids=[zero["id"]], po_no="P") == 409
    assert client.get("/api/money-entries").json() == []
    assert make(expense_ids=[line["id"], line["id"]], po_no="P") == 201
    assert client.get("/api/money-entries").json()[0]["amount"] == 50


def test_po_note_can_change_but_not_its_amount(client):
    line = spend(client, 50)
    po = client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P"}).json()
    body = {"date": po["date"], "kind": "PO", "amount": 50, "po_no": "P", "note": "sent"}
    assert client.put(f"/api/money-entries/{po['id']}", json=body).status_code == 200
    assert client.put(f"/api/money-entries/{po['id']}", json={**body, "kind": "Advance"}).status_code == 409


def test_paise_add_up(client):
    add(client, "money-entries", date="2026-12-01", kind="Advance", amount=1)
    ids = [spend(client, 0.1)["id"] for _ in range(10)]
    assert client.post("/api/money/make-po", json={"expense_ids": ids}).status_code == 201
    assert client.get("/api/money/balance").json()["balance"] == 0


# ---------- awkward input ----------

@pytest.mark.parametrize("body", [
    {"date": "2026-02-30", "category": "Diesel", "qty": 1, "amount": 1},
    {"date": "2026-12-01", "category": "Sweets", "amount": 1},
    {"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": "abc"},
    {"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": "Infinity"},
    {"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": "NaN"},
    {"date": "2026-12-01", "category": "Diesel", "amount": 1, "qty": -3},
    {"category": "Diesel", "qty": 1, "amount": 1},
])
def test_bad_expense_is_refused(client, body):
    assert client.post("/api/expenses", json=body).status_code == 422
    assert client.get("/api/expenses").json() == []


def test_missing_records(client):
    assert client.put("/api/drivers/99", json={"name": "x"}).status_code == 404
    assert client.delete("/api/drivers/99").status_code == 404
    assert client.patch("/api/trips/99/status", json={"status": "Done"}).status_code == 404
    assert client.post("/api/vehicles", json={"vehicle_no": "MH1", "driver_id": 99}).status_code == 409


def test_hindi_and_pasted_control_characters_export(client):
    add(client, "drivers", name="राजू\x0bकांगणे", remarks="line\x00end")
    for url in ["/api/drivers/export.xlsx", "/api/export.xlsx", "/api/reports/drivers.xlsx",
                "/api/reports/full.xlsx"]:
        assert client.get(url).status_code == 200, url
    book = openpyxl.load_workbook(io.BytesIO(client.get("/api/drivers/export.xlsx").content))
    assert "राजू" in book.active["A2"].value


def test_renaming_a_vehicle_keeps_its_expenses(client):
    car = add(client, "vehicles", vehicle_no="MH21AA0001")
    line = spend(client, 10, vehicle_no="MH21AA0001")
    other = spend(client, 10, vehicle_no="MH99ZZ9999")
    client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P"})
    assert client.put(f"/api/vehicles/{car['id']}", json={"vehicle_no": "MH21AA0002"}).status_code == 200
    numbers = {x["id"]: x["vehicle_no"] for x in client.get("/api/expenses").json()}
    assert numbers == {line["id"]: "MH21AA0002", other["id"]: "MH99ZZ9999"}
