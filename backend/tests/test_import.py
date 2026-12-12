from pathlib import Path

import pytest

WORKBOOK = Path(__file__).resolve().parents[2] / "docs" / "supports" / "STH Program 2026-27.xlsx"


@pytest.mark.skipif(not WORKBOOK.exists(), reason="real workbook not present")
def test_import_matches_the_sheet(client):
    from import_excel import ImportStop, import_workbook

    import_workbook(WORKBOOK)
    get = lambda path: client.get(path).json()

    vehicles = get("/api/vehicles")
    assert len(vehicles) == 32
    assert sum(v["wheels"] == "4W" for v in vehicles) == 12

    balance = get("/api/money/balance")
    assert (balance["advance"], balance["billed"], balance["unbilled"], balance["balance"]) == (
        255000, 140039, 20650, 114961)

    expenses = get("/api/expenses")
    first = [x for x in expenses if x["date"] in ("2026-12-02", "2026-12-03")]
    assert sum(x["amount"] for x in first) == 32849
    by = lambda cat: sum(x["amount"] for x in first if x["category"] == cat)
    assert (by("Diesel"), by("Petrol"), by("CNG")) == (13000, 14500, 944)
    assert sum(x["amount"] for x in expenses if x["date"] == "2026-12-04") == 14789
    assert all(x["po_id"] is None for x in expenses if x["date"] == "2026-12-05")

    assert len(get("/api/trips?direction=Arrival")) == 17
    assert len(get("/api/trips?direction=Departure")) == 16
    assert len(get("/api/stay-locations")) == 8
    assert not any(x["vehicle_no"] == "2983" for x in expenses)
    assert len(get("/api/action-plan")) == 17

    with pytest.raises(ImportStop):
        import_workbook(WORKBOOK)
    import_workbook(WORKBOOK, reset=True)
    assert get("/api/money/balance")["balance"] == 114961
