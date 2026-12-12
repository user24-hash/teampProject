"""The one-time import: cleaning rules, and "all or nothing" when something is wrong."""
import datetime as dt
from pathlib import Path

import openpyxl
import pytest

from corrections import fix_guest_names, fix_person
from import_excel import Importer, ImportStop, as_date, date_range, import_workbook, text

WORKBOOK = Path(__file__).resolve().parents[2] / "docs" / "supports" / "STH Program 2026-27.xlsx"
needs_workbook = pytest.mark.skipif(not WORKBOOK.exists(), reason="real workbook not present")


def test_cell_cleaning():
    assert text(" - ") == "" and text(9000000001.0) == "9000000001" and text("a \n b") == "a b"
    assert as_date("30-12-26") == dt.date(2026, 12, 30)
    assert as_date(" -") is None
    assert date_range("25-12-2026 \nTo 30-12-26") == (dt.date(2026, 12, 25), dt.date(2026, 12, 30))


def test_spelling_corrections():
    assert fix_guest_names("Sunyaji, Setup Mgnr") == "Shoonya Ji, Setup Manager"
    assert fix_person("  raju   kangane ") == "RAJU KANGNE"


def test_vehicle_number_matching():
    class Car:
        def __init__(self, no):
            self.vehicle_no, self.wheels = no, "2W"

    importer = Importer(None, None)
    importer.vehicles = {no: Car(no) for no in ["MH20EA1111", "MH21AB2222", "MH22CD2222"]}
    assert importer.match_vehicle("mh20 ea 1111")[0] == "MH20EA1111"
    assert importer.match_vehicle("1111")[0] == "MH20EA1111"  # unique last digits
    assert importer.match_vehicle("2222")[1] is None  # two vehicles fit: do not guess
    assert importer.match_vehicle("2983") == ("MH21CE2983", None)  # corrected, not in master
    assert importer.match_vehicle("Jalna bus") == ("JALNA BUS", None)


def changed_copy(tmp_path, sheet, cell, value):
    book = openpyxl.load_workbook(WORKBOOK, data_only=True)
    if cell:
        book[sheet][cell] = value
    else:
        del book[sheet]
    path = tmp_path / "changed.xlsx"
    book.save(path)
    return path


@needs_workbook
@pytest.mark.parametrize("sheet, cell, value, message", [
    ("ADVANCE DETAILS", "G8", 999, "no PO of that amount"),
    ("ACTION PLAN", None, None, "missing from the workbook"),
])
def test_a_failed_import_changes_nothing(client, tmp_path, sheet, cell, value, message):
    client.post("/api/drivers", json={"name": "Already here"})
    with pytest.raises(ImportStop, match=message):
        import_workbook(changed_copy(tmp_path, sheet, cell, value), reset=True)
    assert [d["name"] for d in client.get("/api/drivers").json()] == ["Already here"]
    assert client.get("/api/vehicles").json() == []


@needs_workbook
def test_reimport_keeps_the_history(client):
    import_workbook(WORKBOOK)
    driver = client.get("/api/drivers").json()[0]
    client.put(f"/api/drivers/{driver['id']}", json={"name": "Renamed"})
    import_workbook(WORKBOOK, reset=True)
    assert [x["action"] for x in client.get("/api/history").json()] == ["Imported", "Edited", "Imported"]


@needs_workbook
def test_imported_details(client):
    import_workbook(WORKBOOK)
    drivers = {d["name"]: d for d in client.get("/api/drivers").json()}
    assert drivers["MAULI - CRUSER"]["pay_basis"] == "Day"
    assert len(drivers) == 13
    plans = {p["department"]: p for p in client.get("/api/action-plan").json()}
    security = plans["SAFETY/SECURITY/CAMERA MAN"]
    assert (security["from_date"], security["to_date"]) == ("2026-12-25", "2026-12-30")
    pos = [e for e in client.get("/api/money-entries?kind=PO").json() if e["po_no"]]
    assert [(e["po_no"], e["amount"]) for e in pos] == [("IMPORT-1", 32849), ("IMPORT-2", 14789)]
    awaited = [t for t in client.get("/api/trips?direction=Departure").json() if not t["date"]]
    assert len(awaited) == 4
