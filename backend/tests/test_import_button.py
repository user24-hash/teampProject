"""The first-time import button: the blank format and the old workbook."""
import datetime as dt
import io

import openpyxl
import pytest
from test_import import WORKBOOK

from import_template import MAX_BYTES, SHEETS, XLSX, blank_format


def filled(**sheets) -> bytes:
    """The blank format with rows typed in. Keys are sheet names with _ for spaces; rows are {heading: value}."""
    book = openpyxl.load_workbook(io.BytesIO(blank_format()))
    for key, rows in sheets.items():
        sheet = book[key.replace("_", " ")]
        headings = [c.value for c in sheet[1]]
        for number, row in enumerate(rows, start=2):
            for heading, value in row.items():
                sheet.cell(number, headings.index(heading) + 1, value)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def good():
    return dict(
        Drivers=[{"Name": "Lakhan", "Contact no.": 9000000001, "Salary": 12000, "Active": "yes"}],
        Vehicles=[{"Type": "4w", "Vehicle no.": "mh21 bq-5859", "Driver": "LAKHAN"}],
        Advances_and_POs=[{"Date": dt.date(2026, 12, 1), "Type": "Advance", "Amount": 10000},
                          {"Date": "03-12-2026", "Type": "PO", "Amount": 700, "PO no.": "P-1"}],
        Expenses=[{"Date": "02-12-2026", "Header": "diesel", "Quantity": 5, "Amount": 500, "PO no.": "p-1",
                   "Vehicle no.": "MH21 BQ 5859"},
                  {"Date": "02-12-2026", "Header": "Parking", "Amount": 200, "PO no.": "P-1"},
                  {"Date": "04-12-2026", "Header": "Other", "Amount": 300, "Collect from Store": "Yes"}],
        Arrivals=[{"Arrival date": "23-12-2026", "Time": "14:30", "Guest name": "Maa", "Car": "MH21BQ5859",
                   "Driver": "Lakhan"}],
        Departures=[{"Guest name": "Ji", "Time": dt.time(6, 5), "Car needed": "No"}],
        Action_Plan=[{"Department": "Kitchen", "Strength": 4, "4W": 1}],
        Stay_locations=[{"Location": "Ashram", "Capacity": 50}],
    )


def send(client, data, save=False, content_type=XLSX):
    return client.post(f"/api/import?save={str(save).lower()}&name=mine.xlsx", content=data,
                       headers={"Content-Type": content_type})


def empty(client):
    return client.get("/api/import/status").json()["empty"]


def test_blank_format_has_every_sheet_and_no_data(client):
    response = client.get("/api/import/format.xlsx")
    book = openpyxl.load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["How to fill", *SHEETS]
    assert all(book[name].max_row == 1 for name in SHEETS)
    # Excel must keep a typed date as typed, so the app can read it day first.
    assert book["Expenses"].column_dimensions["A"].number_format == "@"
    assert send(client, response.content, save=True).json()["errors"] == ["The file has no data."]
    assert empty(client)


def test_check_saves_nothing_and_import_saves_everything(client):
    data = filled(**good())
    checked = send(client, data).json()
    assert checked["errors"] == [] and not checked["saved"], checked
    assert checked["money"]["balance"] == 10000 - 700
    assert empty(client)

    assert send(client, data, save=True).json()["saved"]
    get = lambda path: client.get("/api/" + path).json()
    car, driver = get("vehicles")[0], get("drivers")[0]
    assert (car["vehicle_no"], car["wheels"], car["driver_id"]) == ("MH21BQ5859", "4W", driver["id"])
    assert driver["phone"] == "9000000001"
    po = next(e for e in get("money-entries") if e["kind"] == "PO")
    lines = get("expenses")
    assert sorted(x["amount"] for x in lines if x["po_id"] == po["id"]) == [200, 500]
    assert next(x for x in lines if x["amount"] == 500)["vehicle_no"] == "MH21BQ5859"
    assert next(x for x in lines if x["amount"] == 300)["from_store"]
    arrival = get("trips?direction=Arrival")[0]
    assert (arrival["date"], arrival["time"], arrival["vehicle_id"]) == ("2026-12-23", "14:30:00", car["id"])
    assert not get("trips?direction=Departure")[0]["needs_car"]
    assert get("money/balance")["balance"] == 9300
    history = get("history")
    assert [h["action"] for h in history if h["title"] == "mine.xlsx"] == ["Imported"]

    again = send(client, data, save=True)
    assert again.status_code == 409 and "already has data" in again.json()["detail"]
    assert len(get("expenses")) == 3


@pytest.mark.parametrize("sheet, row, expected", [
    ("Expenses", {"Date": "02-12-2026", "Header": "Diesel", "Quantity": 1}, "Expenses, row 2: Amount is required."),
    ("Expenses", {"Date": "02-12-2026", "Header": "Fuel", "Amount": 1}, "Header: 'Fuel' must be one of"),
    ("Expenses", {"Date": "31-02-2026", "Header": "CNG", "Quantity": 1, "Amount": 1}, "Date: '31-02-2026' is not a date"),
    ("Expenses", {"Date": "02-12-2026", "Header": "CNG", "Quantity": 1, "Amount": "3,500"}, "Amount: '3,500' is not a number"),
    ("Expenses", {"Date": "02-12-2026", "Header": "CNG", "Quantity": 1, "Amount": -5}, "Amount: Input should be greater"),
    ("Expenses", {"Date": "02-12-2026", "Header": "CNG", "Quantity": 1, "Amount": 1, "PO no.": "X"}, "exactly one PO"),
    ("Vehicles", {"Type": "4W", "Vehicle no.": "AB1", "Driver": "Nobody"}, "'Nobody' is not in the Drivers"),
    ("Arrivals", {"Guest name": "A", "Car": "ZZ9"}, "'ZZ9' is not in the Vehicles"),
    ("Arrivals", {"Guest name": "A", "Time": "25:00"}, "is not a time"),
    ("Arrivals", {"Guest name": "A", "Guests": 1.5}, "Arrivals, row 2: Guests:"),
])
def test_a_bad_value_is_named_and_nothing_is_saved(client, sheet, row, expected):
    rows = {sheet: [row], "Drivers": [{"Name": "Fine"}]}
    result = send(client, filled(**rows), save=True).json()
    assert not result["saved"] and any(expected in e for e in result["errors"]), result["errors"]
    assert empty(client)


def test_duplicates_headings_sheets_and_po_totals(client):
    result = send(client, filled(Vehicles=[{"Type": "4W", "Vehicle no.": "AB 1"}, {"Type": "2W", "Vehicle no.": "ab1"}],
                                 Drivers=[{"Name": "Ram"}, {"Name": "ram"}],
                                 Stay_locations=[{"Location": "A"}, {"Location": "a"}]), save=True).json()
    assert len([e for e in result["errors"] if "listed twice" in e]) == 3, result["errors"]

    book = openpyxl.load_workbook(io.BytesIO(filled(Drivers=[{"Name": "Ram"}])))
    book["Drivers"]["B1"] = "Phnoe"
    book.create_sheet("Expense").append(["Amount"])
    out = io.BytesIO()
    book.save(out)
    errors = send(client, out.getvalue(), save=True).json()["errors"]
    assert "Drivers: unknown heading 'Phnoe'." in errors
    assert any("Sheet 'Expense' is not part" in e for e in errors)

    short = dict(Advances_and_POs=[{"Date": "01-12-2026", "Type": "PO", "Amount": 100, "PO no.": "P"}],
                 Expenses=[{"Date": "01-12-2026", "Header": "CNG", "Quantity": 1, "Amount": 90, "PO no.": "P"}])
    assert "add up to 90.00" in send(client, filled(**short), save=True).json()["errors"][0]
    assert empty(client)


def test_wrong_files_get_a_plain_message(client):
    assert "not an Excel" in send(client, b"hello").json()["detail"]
    other = openpyxl.Workbook()
    out = io.BytesIO()
    other.save(out)
    assert "neither" in send(client, out.getvalue()).json()["detail"]
    assert send(client, b"x" * (MAX_BYTES + 1)).status_code == 413
    # a form on another website cannot send this content type
    assert send(client, filled(**good()), save=True, content_type="text/plain").status_code == 415
    assert empty(client)


@pytest.mark.skipif(not WORKBOOK.exists(), reason="real workbook not present")
def test_the_old_workbook_through_the_button(client):
    data = WORKBOOK.read_bytes()
    checked = send(client, data).json()
    assert checked["format"] == "Old workbook" and checked["money"]["balance"] == 114961 and empty(client)
    assert send(client, data, save=True).json()["saved"]
    rows = {x["name"]: x["rows"] for x in checked["lists"]}
    assert (rows["Vehicles"], rows["Arrivals"], rows["Departures"], rows["Stay locations"]) == (32, 17, 16, 8)
    assert client.get("/api/money/balance").json()["balance"] == 114961


@pytest.mark.skipif(not WORKBOOK.exists(), reason="real workbook not present")
def test_a_broken_old_workbook_saves_nothing(client):
    book = openpyxl.load_workbook(WORKBOOK, data_only=True)  # keep what Excel calculated
    book.remove(next(ws for ws in book.worksheets if ws.title.strip().upper() == "ACTION PLAN"))
    out = io.BytesIO()
    book.save(out)
    result = send(client, out.getvalue(), save=True).json()
    assert not result["saved"] and "ACTION PLAN" in result["errors"][0]
    assert empty(client)
