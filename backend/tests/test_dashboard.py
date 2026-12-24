import datetime as dt
from concurrent.futures import ThreadPoolExecutor

from test_features import add, spend

TODAY = dt.date.today().isoformat()


def mark(client, ids, status, day=TODAY):
    return client.post("/api/attendance/mark", json={"date": day, "driver_ids": ids, "status": status})


def dashboard(client, query=""):
    return client.get(f"/api/summary{query}").json()


def test_attendance_mark_change_and_remove(client):
    a, b = add(client, "drivers", name="A"), add(client, "drivers", name="B")
    assert mark(client, [a["id"], b["id"]], "Present").status_code == 200
    mark(client, [a["id"]], "Half day")
    rows = client.get(f"/api/attendance?date={TODAY}").json()
    assert sorted(r["status"] for r in rows) == ["Half day", "Present"]  # one mark per driver per day
    mark(client, [a["id"]], "")
    assert len(client.get("/api/attendance").json()) == 1
    assert mark(client, [999], "Present").status_code == 404
    assert mark(client, [a["id"]], "Sick").status_code == 422
    assert client.post("/api/attendance", json={"date": TODAY, "driver_id": b["id"], "status": "Leave"}).status_code == 409
    assert client.delete(f"/api/drivers/{b['id']}").status_code == 409  # has attendance
    assert any(h["what"] == "Attendance" and h["title"].startswith("A ") for h in client.get("/api/history").json())


def test_attendance_report(client):
    a = add(client, "drivers", name="A")
    mark(client, [a["id"]], "Present", "2026-12-01")
    mark(client, [a["id"]], "Half day", "2026-12-02")
    mark(client, [a["id"]], "Absent", "2026-12-03")
    by_driver, by_day = client.get("/api/reports/attendance").json()["tables"]
    assert by_driver["rows"] == [["A", 1, 1, 0, 1, 1.5]]
    assert len(by_day["rows"]) == 3
    ranged = client.get("/api/reports/attendance?start=2026-12-02&end=2026-12-02").json()["tables"][0]
    assert ranged["rows"] == [["A", 0, 1, 0, 0, 0.5]]


def test_vehicles_total_against_allocated(client):
    driver = add(client, "drivers", name="A")
    car = add(client, "vehicles", vehicle_no="MH1", wheels="4W", driver_id=driver["id"])
    add(client, "vehicles", vehicle_no="MH2", wheels="4W")
    add(client, "departments", name="Ground")
    add(client, "action-plan", department="Ground", from_date="2026-12-20", to_date="2026-12-22", four_wh=2)
    for name, time in (("G1", "09:00"), ("G2", "15:00")):  # the same car twice counts once
        add(client, "trips", direction="Arrival", guest_name=name, date="2026-12-21", time=time, vehicle_id=car["id"])
    four = dashboard(client, "?day=2026-12-21")["vehicle_day"]["rows"][0]
    assert (four["total"], four["with_driver"], four["teams"], four["guests"], four["free"]) == (2, 1, 2, 1, -1)
    after = dashboard(client, "?day=2026-12-23")["vehicle_day"]["rows"][0]
    assert (after["teams"], after["guests"], after["free"], after["whole_plan"]) == (0, 0, 2, 2)


def test_work_to_do_spending_and_driver_away_on_a_trip(client):
    driver = add(client, "drivers", name="A")
    add(client, "trips", direction="Departure", guest_name="G", date=TODAY, driver_id=driver["id"])
    spend(client, 100)
    spend(client, 40, category="Petrol", qty=1)
    data = dashboard(client)
    work = {w["label"]: w for w in data["work"]}
    assert work["Today's departures"]["count"] == 1 and work["Today's departures"]["page"] == "departures"
    assert work["Create PO request"]["amount"] == 140
    assert work["Mark attendance"]["count"] == 1
    assert data["spend"]["by_category"] == [["Diesel", 100], ["Petrol", 40]]
    assert sum(v for _, v in data["spend"]["by_category"]) == data["money"]["spent"]
    assert data["attendance"]["clashes"] == []
    mark(client, [driver["id"]], "Absent")
    away = dashboard(client)["attendance"]
    assert away["not_marked"] == 0 and away["clashes"] == ["A (absent): departure of G"]


def test_empty_dashboard(client):
    data = dashboard(client)
    assert data["work"] == [] and data["spend"] == {"by_category": [], "by_day": []}
    assert data["attendance"]["total"] == 0


def test_each_trip_line_counts_only_its_own_screen(client):
    for direction in ("Arrival", "Departure", "Departure"):
        add(client, "trips", direction=direction, guest_name="G")
    work = {(w["label"], w["page"]): w["count"] for w in dashboard(client)["work"]}
    assert work[("Assign car: arrivals", "arrivals")] == 1
    assert work[("Assign car: departures", "departures")] == 2


def test_marking_at_the_same_moment(client):
    ids = [add(client, "drivers", name=f"D{n}")["id"] for n in range(10)]
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda s: mark(client, ids, s).status_code, ["Present", "Absent", ""] * 8))
    assert set(codes) == {200}


def test_a_mark_still_counts_after_the_driver_is_made_inactive(client):
    driver = add(client, "drivers", name="A")
    mark(client, [driver["id"]], "Present")
    client.put(f"/api/drivers/{driver['id']}", json={"name": "A", "active": False})
    info = dashboard(client)["attendance"]
    assert info["counts"]["Present"] == 1 and info["total"] == 1


def test_audit_vehicles_out_on_the_register_are_not_free_and_departments_add_up(client):
    import datetime as dt
    today = dt.date.today().isoformat()
    bike = client.post("/api/vehicles", json={"vehicle_no": "MH21ZZ0001", "wheels": "2W"}).json()
    client.post("/api/vehicles", json={"vehicle_no": "MH21ZZ0002", "wheels": "2W"})
    client.post("/api/vehicle-register", json={"date": today, "person_name": "Out", "vehicle_id": bike["id"], "time_out": "09:00"})
    two = next(r for r in client.get("/api/summary").json()["vehicle_day"]["rows"] if r["type"] == "2 Wheelers")
    assert (two["total"], two["staff"], two["free"]) == (2, 1, 1)
    client.post("/api/expenses", json={"date": "2026-12-01", "category": "Parking", "amount": 100})
    client.post("/api/money-entries", json={"date": "2026-12-01", "kind": "PO", "amount": 500})  # a PO with no lines
    rows = client.get("/api/reports/spend-by-department").json()["tables"][0]
    assert rows["rows"] == [["(PO without expense lines)", 1, 500], ["(not entered)", 1, 100]]
    assert rows["total"][2] == client.get("/api/summary").json()["money"]["spent"] == 600
