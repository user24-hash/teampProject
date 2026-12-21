import io

import openpyxl

from test_features import add, spend


def history(client, query=""):
    return client.get(f"/api/history?{query}").json()


def test_add_edit_delete_are_recorded(client):
    driver = add(client, "drivers", name="Old Name", phone="9000000001")
    client.put(f"/api/drivers/{driver['id']}", json={"name": "New Name", "phone": "9000000001"})
    client.delete(f"/api/drivers/{driver['id']}")
    deleted, edited, added = history(client)
    assert [x["action"] for x in (added, edited, deleted)] == ["Added", "Edited", "Deleted"]
    assert edited["changes"] == "name: Old Name → New Name"
    # A deleted entry keeps all its values, so it can be typed in again.
    assert "name: New Name" in deleted["changes"] and "phone: 9000000001" in deleted["changes"]
    assert all(x["computer"] and x["at"] and x["what"] == "Driver" for x in history(client))


def test_saving_without_changes_or_a_refused_change_records_nothing(client):
    car = add(client, "vehicles", vehicle_no="MH1")
    add(client, "trips", direction="Arrival", guest_name="G", vehicle_id=car["id"])
    count = len(history(client))
    client.put(f"/api/vehicles/{car['id']}", json={"vehicle_no": "MH1"})
    assert client.delete(f"/api/vehicles/{car['id']}").status_code == 409
    client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": -1})
    assert len(history(client)) == count


def test_ids_are_written_as_names_and_status_changes_show(client):
    driver = add(client, "drivers", name="Raju")
    trip = add(client, "trips", direction="Arrival", guest_name="G")
    client.put(f"/api/trips/{trip['id']}", json={"direction": "Arrival", "guest_name": "G", "driver_id": driver["id"]})
    client.patch(f"/api/trips/{trip['id']}/status", json={"status": "Done"})
    assert history(client)[0]["changes"] == "status: Pending → Done"
    assert history(client)[1]["changes"] == "driver: (empty) → Raju"


def test_po_changes_are_recorded(client):
    line = spend(client, 100)
    po = client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P-9"}).json()
    assert any(x["what"] == "Expense" and x["changes"] == "PO: (empty) → P-9" for x in history(client))
    client.put(f"/api/expenses/{line['id']}", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 60})
    assert any(x["what"] == "Advance / PO" and "amount: 100 → 60" in x["changes"] for x in history(client))
    client.delete(f"/api/money-entries/{po['id']}")
    assert any(x["changes"] == "PO: P-9 → (empty)" for x in history(client))


def test_history_search_download_and_backup(client):
    add(client, "drivers", name="Findable")
    add(client, "stay-locations", name="N5")
    assert len(history(client, "q=findable")) == 1
    assert history(client, "start=2000-01-01&end=2000-01-02") == []
    content = client.get("/api/history/export.xlsx?q=findable").content
    assert openpyxl.load_workbook(io.BytesIO(content)).active.max_row == 2
    backup = openpyxl.load_workbook(io.BytesIO(client.get("/api/export.xlsx").content))
    assert backup["history"].max_row == 3
    assert client.delete("/api/history/1").status_code == 404 or client.delete("/api/history/1").status_code == 405


def test_history_of_one_entry(client):
    old = add(client, "drivers", name="Gone")
    client.delete(f"/api/drivers/{old['id']}")
    new = add(client, "drivers", name="New")  # SQLite gives it the same number
    add(client, "stay-locations", name="N5")
    client.put(f"/api/drivers/{new['id']}", json={"name": "New", "phone": "9"})
    own = history(client, f"resource=drivers&record_id={new['id']}")
    assert [x["action"] for x in own] == ["Edited", "Added"]
    assert own[0]["changes"] == "phone: (empty) → 9"
