"""One test for each fault found by the code audit."""
import datetime as dt
import io

import openpyxl

DAY = "2026-12-07"


def add(client, resource, **data):
    response = client.post(f"/api/{resource}", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def expense(client, amount=100, **more):
    return add(client, "expenses", date=DAY, category="Other", amount=amount, **more)


def test_search_finds_car_and_driver_names(client):
    driver = add(client, "drivers", name="Ravi")
    car = add(client, "vehicles", vehicle_no="MH21AA1111", driver_id=driver["id"])
    add(client, "trips", direction="Arrival", guest_name="G", vehicle_id=car["id"], driver_id=driver["id"])
    assert len(client.get("/api/trips?q=mh21aa").json()) == 1
    assert len(client.get("/api/trips?q=ravi").json()) == 1
    assert client.get("/api/trips?q=yes").json() == []  # tick boxes are not searched


def test_date_like_text_does_not_break_excel(client):
    expense(client, remarks="2026-13-01")
    for url in ("/api/expenses/export.xlsx", "/api/export.xlsx", "/api/reports/full.xlsx"):
        assert client.get(url).status_code == 200, url


def test_make_po_holds_the_lock(client, monkeypatch):
    import money

    line, held, real = expense(client), [], money.MoneyEntry
    monkeypatch.setattr(money, "MoneyEntry", lambda **kw: held.append(money.lock.locked()) or real(**kw))
    assert client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P"}).status_code == 201
    assert held == [True]


def test_delete_from_an_old_screen_is_refused(client):
    line = expense(client)
    old = client.get("/api/expenses").json()[0]["rev"]
    client.put(f"/api/expenses/{line['id']}", json={"date": DAY, "category": "Other", "amount": 200})
    assert client.delete(f"/api/expenses/{line['id']}?rev={old}").status_code == 409
    new = client.get("/api/expenses").json()[0]["rev"]
    assert client.delete(f"/api/expenses/{line['id']}?rev={new}").status_code == 204


def test_a_deleted_number_is_not_used_again(client):
    first = expense(client)
    client.delete(f"/api/expenses/{first['id']}")
    second = expense(client)
    assert second["id"] > first["id"]
    drivers = [add(client, "drivers", name=n)["id"] for n in "ABC"]
    mark = {"date": DAY, "driver_ids": drivers, "status": "Present"}
    assert client.post("/api/attendance/mark", json=mark).status_code == 200  # several new rows at once
    assert len({a["id"] for a in client.get("/api/attendance").json()}) == 3


def test_a_po_cannot_become_zero(client):
    line = expense(client)
    client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P"})
    body = {"date": DAY, "category": "Other", "amount": 0}
    assert client.put(f"/api/expenses/{line['id']}", json=body).status_code == 409
    assert client.get("/api/money-entries").json()[0]["amount"] == 100


def test_a_mistyped_year_does_not_flood_or_break_daily_needs(client):
    for year in (2062, 9999):
        add(client, "trips", direction="Arrival", guest_name="Typo", date=f"{year}-12-31")
    response = client.get("/api/reports/daily-needs")
    assert response.status_code == 200 and len(response.json()["tables"][0]["rows"]) <= 366
    assert client.get("/api/reports/daily-needs?start=9999-12-30").status_code == 200
    assert client.get("/api/reports/full.xlsx").status_code == 200


def test_renames_keep_their_links(client):
    place = add(client, "stay-locations", name="Hall A", capacity=5)
    add(client, "departments", name="D")
    add(client, "action-plan", department="D", strength=20, from_location="hall a")
    client.put(f"/api/stay-locations/{place['id']}", json={"name": "Hall B", "capacity": 5})
    assert client.get("/api/action-plan").json()[0]["from_location"] == "Hall B"

    driver = add(client, "drivers", name="Raju")
    expense(client, paid_to="RAJU")
    add(client, "expenses", date=DAY, category="Driver Salary", amount=500, paid_to="RAJU")
    client.put(f"/api/drivers/{driver['id']}", json={"name": "Raju K"})
    assert sorted(x["paid_to"] for x in client.get("/api/expenses").json()) == ["RAJU", "Raju K"]


def test_run_out_date_counts_quiet_days(client):
    add(client, "money-entries", date=DAY, kind="Advance", amount=100000)
    add(client, "expenses", date=(dt.date.today() - dt.timedelta(days=9)).isoformat(), category="Other", amount=1000)
    assert client.get("/api/summary").json()["money"]["average_per_day"] == 100


def test_large_amounts_are_readable_in_checks(client):
    add(client, "expenses", date=DAY, category="Diesel", qty=1, amount=1234567)
    rows = client.get("/api/reports/checks").json()["tables"][0]["rows"]
    assert any("1,234,567" in r[2] for r in rows)


def test_one_backup_a_day_and_never_overwritten(client, tmp_path, monkeypatch):
    import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "sth.db")
    db.backup()
    assert not (tmp_path / "backups").exists()  # nothing to copy yet
    (tmp_path / "sth.db").write_bytes(b"")
    db.backup()
    copy = tmp_path / "backups" / f"sth-{dt.date.today()}.db"
    stamp = copy.stat().st_mtime_ns
    db.backup()
    assert copy.stat().st_mtime_ns == stamp and not list(copy.parent.glob("*.part"))
