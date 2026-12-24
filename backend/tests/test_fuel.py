"""Km from the register readings; average and fuel left from the fuel expenses."""
import sqlite3

from sqlmodel import create_engine

import db
from test_features import add, tables


def vehicle(client, **fuel):
    return add(client, "vehicles", vehicle_no="MH12AB1234", model="Bolero", **fuel)


def trip(client, v, day, opening, closing, time="09:00"):
    """A trip with no fuel reading, as entered before readings were asked: written straight into the test database."""
    import datetime as dt

    from sqlmodel import Session

    from models import VehicleUse
    with Session(db.engine) as session:
        row = VehicleUse(date=dt.date.fromisoformat(day), person_name="Raju", vehicle_id=v["id"], opening_km=opening,
                         closing_km=closing, approx_km=closing - opening, time_out=dt.time.fromisoformat(time),
                         time_in=dt.time(18))
        session.add(row)
        session.commit()
        return {"id": row.id}


def fill(client, day, litres, full=False, no="mh 12 ab 1234"):
    return add(client, "expenses", date=day, category="Diesel", amount=litres * 90, qty=litres, vehicle_no=no, full_tank=full)


def line(client, v):
    return next(x for x in client.get("/api/fuel/vehicles").json() if x["vehicle_id"] == v["id"])


def test_the_example_average_and_fuel_left(client):
    v = vehicle(client, tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    fill(client, "2026-12-01", 20, full=True)  # counts before the day's trips: the tank is full, 40 L
    trip(client, v, "2026-12-01", 12000, 12120)
    trip(client, v, "2026-12-02", 12120, 12480)
    fill(client, "2026-12-03", 40, full=True)  # 480 km on 40 L
    trip(client, v, "2026-12-04", 12480, 12600)
    trip(client, v, "2026-12-05", 12600, 12840)
    got = line(client, v)
    assert (got["average"], got["rough"], got["fuel_left"], got["last_km"]) == (12, False, 10, 12840)
    vehicles, days, trips, periods = tables(client, "vehicle-km-fuel")
    # no trip here has fuel readings, so there is no fuel used to price: Rs per km stays blank
    assert vehicles["rows"] == [["MH12AB1234", "Bolero", 840, "", 60, 5400, 12, "", 10, "", "", "", "", ""]]
    assert [r[0] for r in days["rows"]] == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]
    assert days["rows"][3] == ["2026-12-04", "MH12AB1234", 12480, 12600, 120, "", 0, 0, 10, 30, "", ""]
    assert periods["rows"] == [["MH12AB1234", "2026-12-01", "2026-12-03", 480, 40, 12]]
    # The date range keeps the running figures but shows only its days.
    vehicles, days, _, _ = tables(client, "vehicle-km-fuel", "start=2026-12-04&end=2026-12-05")
    assert (vehicles["rows"][0][2], vehicles["rows"][0][4], vehicles["rows"][0][5]) == (360, 0, 0) and len(days["rows"]) == 2


def test_rough_average_before_two_full_fills_and_part_fills_count(client):
    v = vehicle(client, tank_litres=40, start_fuel=10, fuel_start_date="2026-12-01")
    trip(client, v, "2026-12-01", 100, 300)
    fill(client, "2026-12-02", 25)
    got = line(client, v)
    assert (got["average"], got["rough"], got["fuel_left"]) == (8, True, None)  # 200 km / 25 L, fuel left not known yet
    fill(client, "2026-12-03", 30, full=True)
    trip(client, v, "2026-12-03", 300, 500)
    fill(client, "2026-12-04", 10)  # a part fill inside the period
    trip(client, v, "2026-12-04", 500, 650)
    fill(client, "2026-12-05", 15, full=True)  # 350 km on 10 + 15 L
    # The fuel at start counts as a known level: 10 + 25 + 30 - 40 = 25 L for the first 200 km, 25 L for the next 350.
    assert (line(client, v)["average"], line(client, v)["rough"]) == (11, False)


def test_untracked_vehicle_and_fuel_before_the_start_date(client):
    plain = add(client, "vehicles", vehicle_no="MH01X1")
    trip(client, plain, "2026-12-01", 0, 50)
    assert line(client, plain)["tracked"] is False and line(client, plain)["last_km"] == 50
    v = vehicle(client, start_fuel=5, fuel_start_date="2026-12-10")
    fill(client, "2026-12-01", 99, full=True)  # before the start: ignored
    trip(client, v, "2026-12-02", 0, 900)
    fill(client, "2026-12-10", 10, full=True)
    trip(client, v, "2026-12-10", 900, 1000)
    fill(client, "2026-12-11", 10, full=True)
    assert line(client, v)["average"] == 10
    # the same vehicles as the Dashboard: every vehicle with trips (km before the fuel start date count too)
    assert [(r[0], r[2]) for r in tables(client, "vehicle-km-fuel")[0]["rows"]] == [("MH12AB1234", 1000), ("MH01X1", 50)]


def test_meter_rules_and_km_run(client):
    v = vehicle(client)
    base = {"date": "2026-12-01", "person_name": "Raju", "vehicle_id": v["id"]}
    for body, words in (({"opening_km": 10, "closing_km": 5, "time_out": "09:00"}, "cannot be less than opening"),
                        ({"closing_km": 5, "time_out": "09:00"}, "opening km before the closing km"),
                        ({"opening_km": 10}, "taken time")):
        refused = client.post("/api/vehicle-register", json=base | body)
        assert refused.status_code == 422 and words in refused.text
    open_trip = add(client, "vehicle-register", **base, opening_km=1000, time_out="08:00", approx_km=99)
    assert open_trip["approx_km"] is None  # Km run comes from the readings only
    got = client.get(f"/api/fuel/last-km?vehicle_id={v['id']}").json()
    assert (got["last_km"], got["open"], got["date"], got["setup_needed"]) == (None, True, "2026-12-01", True)
    done = client.put(f"/api/vehicle-register/{open_trip['id']}", json=base | {"opening_km": 1000, "closing_km": 1042.5,
                                                                               "time_out": "08:00", "time_in": "12:00"}).json()
    assert done["approx_km"] == 42.5
    assert client.get(f"/api/fuel/last-km?vehicle_id={v['id']}").json()["last_km"] == 1042.5
    old = add(client, "vehicle-register", date="2026-11-01", person_name="Old", vehicle_id=v["id"], approx_km=30,
              time_out="09:00", time_in="10:00")
    assert old["approx_km"] == 30  # an entry without readings keeps its approx km


def test_checks_for_km_gaps_open_trips_and_fuel(client):
    v = vehicle(client, tank_litres=30, start_fuel=5, fuel_start_date="2026-12-01")
    fill(client, "2026-12-01", 10, full=True)
    trip(client, v, "2026-12-01", 100, 200)
    fill(client, "2026-12-02", 10, full=True)  # average 10 km/L
    trip(client, v, "2026-12-02", 250, 600)  # starts 50 km after the last closing; uses 35 L of the 30 in the tank
    add(client, "vehicle-register", date="2026-12-03", person_name="Late", vehicle_id=v["id"], opening_km=600,
        opening_fuel=0, time_out="09:00")
    what = [r[2] for r in tables(client, "checks")[0]["rows"]]
    assert "MH12AB1234 on 02-12-2026: opening km 250, but the last closing km was 200" in what
    assert "MH12AB1234 on 03-12-2026 (Late): no closing km" in what
    assert any(w.startswith("MH12AB1234: fuel left is below zero (-5 L)") for w in what)


def test_older_database_gets_the_fuel_columns(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE vehicle (id INTEGER PRIMARY KEY, vehicle_no VARCHAR, wheels VARCHAR)")
    old.execute("CREATE TABLE vehicle_register (id INTEGER PRIMARY KEY, person_name VARCHAR, vehicle_id INTEGER, approx_km FLOAT)")
    old.execute("CREATE TABLE expense (id INTEGER PRIMARY KEY, category VARCHAR, amount FLOAT)")
    old.execute("INSERT INTO vehicle_register (person_name, approx_km) VALUES ('Raju', 40)")
    old.commit()
    old.close()
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(db, "engine", engine)
    db.init_db()
    db.init_db()
    engine.dispose()
    check = sqlite3.connect(path)
    assert check.execute("SELECT approx_km, opening_km, closing_km FROM vehicle_register").fetchall() == [(40.0, None, None)]
    assert {r[1] for r in check.execute("PRAGMA table_info(vehicle)")} >= {"tank_litres", "start_fuel", "fuel_start_date"}
    assert {"full_tank", "trip_id"} <= {r[1] for r in check.execute("PRAGMA table_info(expense)")}
    check.close()


def test_dashboard_summary_all_vehicles_search_and_range(client):
    v = vehicle(client, tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    fill(client, "2026-12-01", 20, full=True)
    trip(client, v, "2026-12-01", 12000, 12120)
    trip(client, v, "2026-12-02", 12120, 12480)
    fill(client, "2026-12-03", 40, full=True)
    trip(client, v, "2026-12-04", 12480, 12600)
    plain = add(client, "vehicles", vehicle_no="MH01X1", model="Activa", wheels="2W")
    trip(client, plain, "2026-12-02", 0, 50)
    add(client, "vehicles", vehicle_no="MH99Z9")  # no readings, not tracked: not listed
    got = client.get("/api/fuel/summary").json()
    assert [r["vehicle_no"] for r in got["vehicles"]] == ["MH12AB1234", "MH01X1"] and got["days"] == []
    assert got["names"] == ["MH12AB1234", "MH01X1"]
    tracked, other = got["vehicles"]
    report = tables(client, "vehicle-km-fuel")[0]["rows"][0]
    assert [tracked[k] for k in ("km", "litres", "rupees", "average", "fuel_left")] == [report[i] for i in (2, 4, 5, 6, 8)]
    assert (other["km"], other["average"], other["fuel_left"], other["note"]) == (50, None, None, "fuel not tracked")
    one = client.get("/api/fuel/summary?vehicle=mh 12 ab").json()
    assert one["vehicle"] == "MH12AB1234" and [d["date"] for d in one["days"]] == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]
    assert client.get("/api/fuel/summary?vehicle=activa").json()["days"][0]["km"] == 50
    ranged = client.get("/api/fuel/summary?vehicle=MH12AB1234&start=2026-12-04&end=2026-12-04").json()
    assert (ranged["vehicles"][0]["km"], ranged["vehicles"][0]["fuel_left"], len(ranged["days"])) == (120, 30, 1)



def reading(client, v, day, opening, closing, left, start, time="09:00"):
    """A trip with all four readings: km out and back, fuel out (start) and back (left)."""
    return add(client, "vehicle-register", date=day, person_name="Raju", vehicle_id=v["id"], opening_km=opening,
               closing_km=closing, opening_fuel=start, closing_fuel=left, time_out=time, time_in="18:00")


def test_fuel_left_read_after_each_trip_gives_the_average(client):
    v = vehicle(client, tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    reading(client, v, "2026-12-01", 12000, 12120, 10, 20)  # used 20 - 10 = 10 L
    fill(client, "2026-12-02", 30)  # a part fill
    reading(client, v, "2026-12-02", 12120, 12360, 20, 40)  # out with 10 + 30 = 40 L, used 40 - 20 = 20 L
    got = line(client, v)
    assert (got["average"], got["rough"], got["fuel_left"]) == (12, False, 20)  # 360 km / 30 L
    _, days, _, periods = tables(client, "vehicle-km-fuel")
    assert [(r[0], r[8], r[9]) for r in days["rows"]] == [("2026-12-01", 10, 10), ("2026-12-02", 20, 20)]
    assert periods["rows"] == [["MH12AB1234", "2026-12-01", "2026-12-01", 120, 10, 12],
                               ["MH12AB1234", "2026-12-02", "2026-12-02", 240, 20, 12]]
    # A trip with no reading in between: its km counts in the next stretch, and fuel left falls by km / average.
    trip(client, v, "2026-12-03", 12360, 12480)
    assert line(client, v)["fuel_left"] == 10
    assert client.get(f"/api/fuel/last-km?vehicle_id={v['id']}").json()["last_fuel"] == 20


def test_reading_rules_and_the_fuel_went_up_check(client):
    v = vehicle(client, tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    base = {"date": "2026-12-01", "person_name": "Raju", "vehicle_id": v["id"], "opening_km": 100, "time_out": "09:00",
            "time_in": "10:00"}
    no_start = client.post("/api/vehicle-register", json=base | {"closing_km": 150, "closing_fuel": 10})
    assert no_start.status_code == 422 and "opening fuel" in no_start.text
    base["opening_fuel"] = 20
    missing = client.post("/api/vehicle-register", json=base | {"closing_km": 150})
    assert missing.status_code == 422 and "closing fuel" in missing.text
    back = client.post("/api/vehicle-register", json=base)  # a return time without the closing readings
    assert back.status_code == 422 and "closing km and the closing fuel" in back.text
    over = client.post("/api/vehicle-register", json=base | {"closing_km": 150, "closing_fuel": 45})
    assert over.status_code == 422 and "more than the tank (40 L)" in over.text
    alone = client.post("/api/vehicle-register", json=base | {"closing_fuel": 10})
    assert alone.status_code == 422 and "closing km with the fuel left" in alone.text
    plain = add(client, "vehicles", vehicle_no="MH01X1")
    add(client, "vehicle-register", **(base | {"vehicle_id": plain["id"], "closing_km": 150}))  # not tracked: no reading needed
    reading(client, v, "2026-12-01", 100, 150, 15, 20)
    reading(client, v, "2026-12-02", 150, 200, 30, 15)  # up from 15 to 30 on the trip, with no bill
    what = [r[2] for r in tables(client, "checks")[0]["rows"]]
    assert any(w.startswith("MH12AB1234 on 02-12-2026: fuel left went from 15 L to 30 L with only 0 L") for w in what)



def test_fuel_left_updates_after_each_fuel_expense_line(client):
    v = vehicle(client, tank_litres=40, start_fuel=10, fuel_start_date="2026-12-01")
    reading(client, v, "2026-12-01", 0, 100, 5, 10)  # 10 - 5 = 5 L for 100 km: average 20
    assert line(client, v)["fuel_left"] == 5
    bill = fill(client, "2026-12-02", 15)
    assert line(client, v)["fuel_left"] == 20
    body = {k: val for k, val in bill.items() if k not in ("id", "po_id")}
    client.put(f"/api/expenses/{bill['id']}", json=body | {"qty": 20})
    assert line(client, v)["fuel_left"] == 25
    client.put(f"/api/expenses/{bill['id']}", json=body | {"qty": 20, "full_tank": True})
    assert line(client, v)["fuel_left"] == 40
    fill(client, "2026-12-02", 30, no="MH99ZZ9999")  # another vehicle
    add(client, "expenses", date="2026-12-02", category="Parking", amount=50, vehicle_no="MH12AB1234")
    assert line(client, v)["fuel_left"] == 40
    client.delete(f"/api/expenses/{bill['id']}")
    assert line(client, v)["fuel_left"] == 5


def test_fuel_bill_linked_to_its_trip_counts_inside_it(client):
    v = vehicle(client, tank_litres=40, start_fuel=5, fuel_start_date="2026-12-01")
    night = reading(client, v, "2026-12-01", 1000, 1300, 1, 5, time="22:00")  # back after midnight
    # 20 L filled on the way, at 01:00 on the 2nd: 5 + 20 - 1 = 24 L used on this trip
    bill = add(client, "expenses", date="2026-12-02", category="Diesel", qty=20, amount=1800, trip_id=night["id"])
    assert bill["vehicle_no"] == "MH12AB1234"  # filled in from the trip
    got = line(client, v)
    assert (got["average"], got["fuel_left"]) == (12.5, 1)  # 300 km / 24 L
    assert [r[2] for r in tables(client, "checks")[0]["rows"] if "not linked" in r[2]] == []
    totals = client.get("/api/fuel/trip-totals").json()
    assert totals[str(night["id"])] == {"litres": 20, "rupees": 1800, "count": 1, "label": "01-12 · Raju",
                                        "actual": 24, "expected": None, "over": False, "expected_kmpl": None}
    choices = client.get("/api/fuel/trips?vehicle_no=mh12ab1234&date=2026-12-02").json()
    assert [c["id"] for c in choices] == [night["id"]] and choices[0]["label"].startswith("01-12-2026 · 10:00 PM · Raju")


def test_trip_link_rules_and_the_not_linked_check(client):
    v = vehicle(client, tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    other = add(client, "vehicles", vehicle_no="MH01X1")
    r = reading(client, v, "2026-12-01", 0, 100, 10, 20)
    base = {"date": "2026-12-01", "category": "Diesel", "qty": 5, "amount": 450, "trip_id": r["id"]}
    wrong_car = client.post("/api/expenses", json=base | {"vehicle_no": other["vehicle_no"]})
    assert wrong_car.status_code == 422 and "linked to a trip of MH12AB1234" in wrong_car.text
    too_late = client.post("/api/expenses", json=base | {"date": "2026-12-03"})
    assert too_late.status_code == 422 and "that day or the next" in too_late.text
    linked = add(client, "expenses", **base)
    gone = client.delete(f"/api/vehicle-register/{r['id']}")
    assert gone.status_code == 409 and "1 expense(s) of this trip" in gone.text
    fill(client, "2026-12-01", 7)  # same day as a trip, not linked
    what = [r[2] for r in tables(client, "checks")[0]["rows"]]
    assert "MH12AB1234 on 01-12-2026: fuel bill of 7 L (₹630) is not linked to a trip" in what
    client.delete(f"/api/expenses/{linked['id']}")
    assert client.delete(f"/api/vehicle-register/{r['id']}").status_code == 204



def test_expected_against_actual_for_each_trip_your_bike_example(client):
    bike = add(client, "vehicles", vehicle_no="MH21XY1111", wheels="2W", tank_litres=5, expected_kmpl=45,
               start_fuel=1, fuel_start_date="2026-12-01")
    r = add(client, "vehicle-register", date="2026-12-01", person_name="Ravi", vehicle_id=bike["id"], opening_km=12000,
            opening_fuel=1, time_out="09:00")
    for litres in (0.9, 1.8):  # two small bills during the trip: Rs 100 and Rs 200
        add(client, "expenses", date="2026-12-01", category="Petrol", qty=litres, amount=litres * 110, trip_id=r["id"])
    body = {k: val for k, val in r.items() if k != "id"} | {"closing_km": 12120, "closing_fuel": 0.5, "time_in": "13:00"}
    assert client.put(f"/api/vehicle-register/{r['id']}", json=body).status_code == 200
    got = client.get("/api/fuel/summary?vehicle=MH21XY1111").json()
    trip = got["trips"][0]
    assert (trip["opening_fuel"], trip["refuels"], trip["closing_fuel"], trip["actual"], trip["expected"]) == (1, 2.7, 0.5, 3.2, 2.67)
    assert (trip["diff"], trip["pct"], trip["over"]) == (0.53, 20, True)  # 120 km / 45 km/L = 2.67 L expected
    assert got["vehicles"][0]["compare"] == {"km": 120, "actual": 3.2, "expected": 2.67, "diff": 0.53, "pct": 20, "over": True}
    # The next trip: the app offers the fuel it expects in the tank; typed 0.9 L differs by 0.4 or less: no flag
    assert client.get(f"/api/fuel/last-km?vehicle_id={bike['id']}").json()["fuel_estimate"] == 0.5
    add(client, "vehicle-register", date="2026-12-02", person_name="Ravi", vehicle_id=bike["id"], opening_km=12120,
        opening_fuel=0.1, time_out="09:00")  # 0.4 L less than expected: still fine
    add(client, "vehicles", vehicle_no="MH21XY2222", wheels="2W", tank_litres=5, start_fuel=3, fuel_start_date="2026-12-01")
    what = [r[2] for r in tables(client, "checks")[0]["rows"]]
    assert not any("parked" in w for w in what)
    assert "MH21XY2222: no expected average (km/L) in the Vehicle Master" in what


def test_parked_fuel_flag_and_the_30_day_check(client):
    import datetime as dt
    car = vehicle(client, tank_litres=40, expected_kmpl=10, start_fuel=20, fuel_start_date="2026-01-01")
    day = lambda n: (dt.date.today() - dt.timedelta(days=n)).isoformat()
    reading(client, car, day(3), 0, 120, 4, 20)  # 16 L for 120 km, 12 expected
    reading(client, car, day(2), 120, 200, 0, 3.5)  # out with 3.5 L, 0.5 L less than the 4 L left: parked fuel
    what = lambda: [r[2] for r in tables(client, "checks")[0]["rows"]]
    assert f"MH12AB1234 on {dt.date.fromisoformat(day(2)):%d-%m-%Y}: opening fuel 3.5 L, but about 4 L was expected. " \
           "Fuel may have gone while parked, or a bill is missing" in what()
    assert not any("last 30 days" in w for w in what())  # 19.5 L used against 20 L expected: fine
    fill(client, day(1), 30)
    reading(client, car, day(1), 200, 300, 10, 30)  # 20 L for 100 km, 10 expected
    assert "MH12AB1234: last 30 days 39.5 L used for 300 km, expected 30 L (32% more). " \
           "Check the readings and bills, or the vehicle" in what()


def test_first_trip_sets_up_the_vehicle_in_one_go(client):
    bike = add(client, "vehicles", vehicle_no="MH21XY3333", wheels="2W")
    trip = {"date": "2026-12-05", "person_name": "Ravi", "vehicle_id": bike["id"], "opening_km": 500, "opening_fuel": 2,
            "time_out": "09:00"}
    missing = client.post("/api/fuel/register-with-setup", json={"trip": trip, "setup": {"tank_litres": 5}})
    assert missing.status_code == 422 and "expected average" in missing.text
    assert client.get("/api/vehicle-register").json() == []  # nothing saved
    made = client.post("/api/fuel/register-with-setup", json={"trip": trip, "setup": {"tank_litres": 5, "expected_kmpl": 45}})
    assert made.status_code == 201, made.text
    v = next(x for x in client.get("/api/vehicles").json() if x["id"] == bike["id"])
    assert (v["tank_litres"], v["expected_kmpl"], v["start_fuel"], v["fuel_start_date"]) == (5, 45, 2, "2026-12-05")
    again = client.post("/api/fuel/register-with-setup", json={"trip": trip, "setup": {"tank_litres": 5, "expected_kmpl": 45}})
    assert again.status_code == 409
    hired = add(client, "vehicles", vehicle_no="MH21XY4444")
    plain_trip = trip | {"vehicle_id": hired["id"], "opening_fuel": None, "time_in": "10:00"}
    done = client.post("/api/fuel/register-with-setup", json={"trip": plain_trip, "setup": {"no_fuel_tracking": True}})
    assert done.status_code == 201
    assert next(x for x in client.get("/api/vehicles").json() if x["id"] == hired["id"])["no_fuel_tracking"] is True
    add(client, "vehicle-register", date="2026-12-06", person_name="Ravi", vehicle_id=hired["id"], opening_km=1,
        time_out="09:00")  # not tracked: km only



def test_editing_a_trip_of_a_vehicle_not_set_up_sets_it_up(client):
    bike = add(client, "vehicles", vehicle_no="MH21XY5555", wheels="2W")
    old = add(client, "vehicle-register", date="2026-12-11", person_name="Varun", vehicle_id=bike["id"],
              time_out="14:30", time_in="16:00")  # saved before the bike was set up: no km, no fuel
    trip = {k: v for k, v in old.items() if k != "id"} | {"opening_km": 100, "closing_km": 130, "opening_fuel": 2, "closing_fuel": 1.2}
    missing = client.post("/api/fuel/register-with-setup", json={"trip": trip | {"closing_fuel": None}, "trip_id": old["id"],
                                                                 "setup": {"tank_litres": 5, "expected_kmpl": 45}})
    assert missing.status_code == 422 and "closing fuel" in missing.text
    assert client.get("/api/vehicles").json()[0]["fuel_start_date"] is None  # refused: the set-up is not kept either
    done = client.post("/api/fuel/register-with-setup", json={"trip": trip, "trip_id": old["id"],
                                                              "setup": {"tank_litres": 5, "expected_kmpl": 45}})
    assert done.status_code == 201, done.text
    assert len(client.get("/api/vehicle-register").json()) == 1  # the same trip, updated
    v = client.get("/api/vehicles").json()[0]
    assert (v["start_fuel"], v["fuel_start_date"], v["expected_kmpl"]) == (2, "2026-12-11", 45)
    got = client.get("/api/fuel/summary?vehicle=MH21XY5555").json()["trips"][0]
    assert (got["actual"], got["expected"]) == (0.8, 0.67)


def test_km_and_expected_count_for_trips_before_the_fuel_start(client):
    bike = add(client, "vehicles", vehicle_no="MH21A1765", wheels="2W", model="CD DLX")
    early = add(client, "vehicle-register", date="2026-12-19", person_name="Raju", vehicle_id=bike["id"], opening_km=100,
                closing_km=130, time_out="17:00", time_in="18:00")  # before the bike was set up
    client.put(f"/api/vehicles/{bike['id']}", json={"wheels": "2W", "vehicle_no": "MH21A1765", "model": "CD DLX",
                                                   "tank_litres": 8, "expected_kmpl": 6, "start_fuel": 2,
                                                   "fuel_start_date": "2026-12-21"})
    got = client.get("/api/fuel/summary?vehicle=MH21A1765").json()
    row = got["vehicles"][0]
    assert (row["km"], row["expected_all"], row["compare"]["actual"]) == (30, 5, None)  # 30 km / 6 km/L, no fuel used
    assert [(t["km"], t["expected"], t["actual"]) for t in got["trips"]] == [(30, 5, None)]
    assert got["days"][0]["km"] == 30 and got["days"][0]["expected"] == 5
    assert early["approx_km"] == 30



def test_dashboard_report_and_bills_agree_one_calculation(client):
    """The audit: fuel filled is every fuel bill (also before the fuel start), approx km counts as approx,
    Rs per km prices only the fuel used on trips with readings, and the report shows what the Dashboard shows."""
    car = vehicle(client, tank_litres=40, expected_kmpl=10, start_fuel=20, fuel_start_date="2026-12-10")
    fill(client, "2026-12-01", 50)  # before the fuel start: still fuel filled for this vehicle
    trip(client, car, "2026-12-02", 0, 300)  # km before the start: counted, expected 30 L, no fuel used
    reading(client, car, "2026-12-10", 300, 400, 10, 20)  # 10 L used for 100 km
    plain = add(client, "vehicles", vehicle_no="MH01X1")
    add(client, "vehicle-register", date="2026-12-11", person_name="Approx", vehicle_id=plain["id"], approx_km=20,
        time_out="09:00", time_in="10:00")  # an untracked vehicle with an approx km only
    got = client.get("/api/fuel/summary").json()
    car_row = next(r for r in got["vehicles"] if r["vehicle_no"] == "MH12AB1234")
    assert (car_row["km"], car_row["litres"], car_row["rupees"]) == (400, 50, 4500)
    assert (car_row["expected_all"], car_row["compare"]["actual"], car_row["compare"]["expected"]) == (40, 10, 10)
    assert car_row["per_km"] == 9  # 10 L used at Rs 90 a litre, over 100 km
    other = next(r for r in got["vehicles"] if r["vehicle_no"] == "MH01X1")
    assert (other["km"], other["approx_km"], other["expected_all"]) == (0, 20, None)
    assert (got["totals"]["km"], got["totals"]["approx_km"], got["totals"]["litres"]) == (400, 20, 50)
    report = {r[0]: r for r in tables(client, "vehicle-km-fuel")[0]["rows"]}
    for row in got["vehicles"]:
        r = report[row["vehicle_no"]]
        assert (r[2], r[3] or 0, r[4], r[5]) == (row["km"], row["approx_km"], row["litres"], row["rupees"])
