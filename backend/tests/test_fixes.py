import io

import openpyxl

TRIP = {"direction": "Arrival", "guest_name": "G", "date": "2026-12-20"}


def test_out_of_date_screen_cannot_overwrite(client):
    client.post("/api/trips", json=TRIP)
    opened_earlier = client.get("/api/trips").json()[0]
    url = f"/api/trips/{opened_earlier['id']}"
    assert client.put(url, json={**TRIP, "remarks": "second user"}).status_code == 200

    stale = client.put(f"{url}?rev={opened_earlier['rev']}", json={**TRIP, "remarks": "first user"})
    assert stale.status_code == 409
    assert client.patch(f"{url}/status", json={"status": "Done"}).status_code == 200
    row = client.get("/api/trips").json()[0]
    assert (row["remarks"], row["status"]) == ("second user", "Done")
    assert client.put(f"{url}?rev={row['rev']}", json={**TRIP, "remarks": "fresh"}).status_code == 200
    assert client.patch(f"{url}/status", json={"status": "Nope"}).status_code == 422


def test_vehicle_with_expenses_cannot_be_deleted(client):
    vehicle = client.post("/api/vehicles", json={"vehicle_no": "MH21AB1234"}).json()
    line = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 5,
                                              "vehicle_no": "mh21 ab 1234"}).json()
    refused = client.delete(f"/api/vehicles/{vehicle['id']}")
    assert refused.status_code == 409 and "1 expense line" in refused.json()["detail"]
    client.delete(f"/api/expenses/{line['id']}")
    assert client.delete(f"/api/vehicles/{vehicle['id']}").status_code == 204


def test_excel_report_has_real_dates(client):
    client.post("/api/money-entries", json={"date": "2026-12-01", "kind": "Advance", "amount": 10})
    content = client.get("/api/reports/money-by-day.xlsx").content
    cell = openpyxl.load_workbook(io.BytesIO(content)).active["A2"]
    assert cell.is_date and cell.number_format == "dd-mm-yyyy"


def test_checks_and_daily_needs(client):
    import datetime as dt

    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    client.post("/api/trips", json={**TRIP, "date": tomorrow, "guest_count": 3})
    client.post("/api/stay-locations", json={"name": "N5", "capacity": 2})
    client.post("/api/departments", json={"name": "Food"})
    client.post("/api/action-plan", json={"department": "Food", "strength": 5, "from_location": "n5",
                                          "from_date": tomorrow, "four_wh": 1})
    client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 5})
    client.post("/api/money-entries", json={"date": "2026-12-01", "kind": "PO", "amount": 5})
    found = " | ".join(r[2] for r in client.get("/api/reports/checks").json()["tables"][0]["rows"])
    for text in ("No car for arrival of G", "N5: 5 people, holds 2", "4 Wheelers: 1 needed, only 0",
                 "Fuel with no vehicle", "Balance in hand is below zero"):
        assert text in found
    needs = client.get("/api/reports/daily-needs").json()["tables"][0]["rows"]
    assert needs[-1] == [tomorrow, 1, 3, 0, 0, 1, 5, 0, 1, 0]
    summary = client.get("/api/summary").json()
    assert summary["no_car"] == 1 and summary["arrivals"][0]["guest"] == "G"
