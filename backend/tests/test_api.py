import io

import openpyxl
import pytest

SAMPLES = {
    "vehicles": {"wheels": "4W", "vehicle_no": "mh 21 ab 1234"},
    "drivers": {"name": "Test Driver"},
    "trips": {"direction": "Arrival", "guest_name": "Test Guest", "date": "2026-12-20", "time": "10:00"},
    "expenses": {"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 100},
    "money-entries": {"date": "2026-12-01", "kind": "Advance", "amount": 1000},
    "action-plan": {"department": "Food"},
    "stay-locations": {"name": "N5", "capacity": 4},
    "departments": {"name": "Ops"},
}


@pytest.mark.parametrize("name", SAMPLES)
def test_add_list_edit_delete(client, name):
    if name == "action-plan":  # its department must be in the Department Master
        client.post("/api/departments", json={"name": "Food"})
    made = client.post(f"/api/{name}", json=SAMPLES[name])
    assert made.status_code == 201, made.text
    item = made.json()
    assert len(client.get(f"/api/{name}").json()) == 1
    assert client.put(f"/api/{name}/{item['id']}", json=SAMPLES[name]).status_code == 200
    assert client.get(f"/api/{name}/export.xlsx").status_code == 200
    assert client.delete(f"/api/{name}/{item['id']}").status_code == 204
    assert client.get(f"/api/{name}").json() == []


def test_bad_input_is_refused(client):
    assert client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "amount": -1}).status_code == 422
    assert client.post("/api/drivers", json={"name": "  "}).status_code == 422
    assert client.post("/api/trips", json={"direction": "Up", "guest_name": "x"}).status_code == 422


def test_vehicle_number_is_unique_and_used_records_stay(client):
    driver = client.post("/api/drivers", json={"name": "D"}).json()
    vehicle = client.post("/api/vehicles", json={"vehicle_no": "MH21AB1234", "driver_id": driver["id"]}).json()
    assert client.post("/api/vehicles", json={"vehicle_no": "mh21 ab 1234"}).status_code == 409
    client.post("/api/trips", json={"direction": "Arrival", "guest_name": "G", "vehicle_id": vehicle["id"]})
    assert client.delete(f"/api/vehicles/{vehicle['id']}").status_code == 409
    assert client.delete(f"/api/drivers/{driver['id']}").status_code == 409


def test_search_filter_and_date_range(client):
    client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 1, "paid_to": "Anand"})
    client.post("/api/expenses", json={"date": "2026-12-05", "category": "Petrol", "qty": 1, "amount": 2, "paid_to": "Raju"})
    assert len(client.get("/api/expenses?q=anand").json()) == 1
    assert len(client.get("/api/expenses?category=Petrol").json()) == 1
    assert len(client.get("/api/expenses?from=2026-12-02&to=2026-12-31").json()) == 1


def test_excel_does_not_carry_formulas(client):
    client.post("/api/drivers", json={"name": "=1+1"})
    cell = openpyxl.load_workbook(io.BytesIO(client.get("/api/drivers/export.xlsx").content)).active["A2"]
    assert cell.value == "=1+1" and cell.data_type == "s"


def test_excel_export_shows_names_and_follows_filters(client):
    driver = client.post("/api/drivers", json={"name": "Ramesh"}).json()
    client.post("/api/vehicles", json={"vehicle_no": "MH21AB1234", "driver_id": driver["id"]})
    client.post("/api/vehicles", json={"vehicle_no": "MH21AB9999", "wheels": "2W"})
    content = client.get("/api/vehicles/export.xlsx?wheels=4W").content
    rows = list(openpyxl.load_workbook(io.BytesIO(content)).active.values)
    assert len(rows) == 2
    assert "Driver" in rows[0] and "Ramesh" in rows[1]
