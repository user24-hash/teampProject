import io

import openpyxl

from test_money import expense


def report(client, name):
    return client.get(f"/api/reports/{name}").json()["tables"]


def test_report_totals_agree(client):
    client.post("/api/money-entries", json={"date": "2026-12-01", "kind": "Advance", "amount": 5000})
    client.post("/api/money-entries", json={"date": "2026-12-01", "kind": "PO", "amount": 400})  # no lines
    client.post("/api/vehicles", json={"vehicle_no": "MH21AB1234"})
    expense(client, 100, vehicle_no="MH21AB1234", paid_to="Raju", qty=1)
    line = expense(client, 200, day="2026-12-02", category="Petrol", qty=1, vehicle_no="MH99ZZ0000", paid_to="raju ")
    expense(client, 50, day="2026-12-02", category="Parking")
    client.post("/api/money/make-po", json={"expense_ids": [line["id"]], "po_no": "P"})

    total = 350
    assert report(client, "expenses")[0]["total"][4] == total
    assert report(client, "expenses")[1]["total"][-3] == total
    assert report(client, "fuel-vehicle")[0]["total"][-2] == total
    assert report(client, "spend-by-person")[0]["total"][3] == total
    assert report(client, "po-not-generated")[0]["total"][4] == 150

    balance = client.get("/api/money/balance").json()
    by_day = report(client, "money-by-day")[0]
    assert by_day["rows"][-1][-1] == balance["balance"] == 5000 - 400 - 200


def test_every_report_works_empty_and_downloads(client):
    names = [r["name"] for r in client.get("/api/reports").json()]
    assert len(names) == 17
    for name in names:
        assert client.get(f"/api/reports/{name}").status_code == 200
        assert client.get(f"/api/reports/{name}.xlsx").status_code == 200
    full = client.get("/api/reports/full.xlsx")
    assert openpyxl.load_workbook(io.BytesIO(full.content)).sheetnames
    assert client.get("/api/export.xlsx").status_code == 200
    assert client.get("/api/summary").status_code == 200


def test_excel_keeps_typed_formulas_as_text(client):
    client.post("/api/drivers", json={"name": "=1+1"})
    book = openpyxl.load_workbook(io.BytesIO(client.get("/api/export.xlsx").content))
    cell = book["drivers"]["A2"], [c for c in book["drivers"][2] if c.value == "=1+1"][0]
    assert cell[1].data_type == "s"
