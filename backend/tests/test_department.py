"""Department on expenses: the list from the Action plan, one spelling per name, and the two report tables."""
import io

import openpyxl
from test_features import add, spend, tables
from test_import_button import filled, send


def test_department_is_optional_and_the_list_comes_from_the_action_plan(client):
    assert spend(client, 10)["department"] == ""
    add(client, "action-plan", department="ACCOUNTS DEPTT")
    add(client, "action-plan", department="Food  Deptt")
    spend(client, 20, department="Kitchen")
    spend(client, 30, department="kitchen ")  # the same name, typed again
    assert client.get("/api/departments").json() == ["ACCOUNTS DEPTT", "Food Deptt", "Kitchen"]


def test_a_typed_name_takes_the_known_spelling_on_add_and_edit(client):
    add(client, "action-plan", department="ACCOUNTS DEPTT")
    x = spend(client, 10, department="  accounts   deptt")
    assert x["department"] == "ACCOUNTS DEPTT"
    body = {k: v for k, v in x.items() if k not in ("id", "po_id")} | {"department": "food deptt"}
    assert client.put(f"/api/expenses/{x['id']}", json=body).json()["department"] == "food deptt"  # new: kept as typed
    body["department"] = "Accounts Deptt"
    assert client.put(f"/api/expenses/{x['id']}", json=body).json()["department"] == "ACCOUNTS DEPTT"


def test_import_takes_the_known_spelling(client):
    data = filled(Action_Plan=[{"Department": "STORE & PURCHASE", "Strength": 2}],
                  Expenses=[{"Date": "02-12-2026", "Header": "Diesel", "Amount": 50, "Department": "store & purchase"},
                            {"Date": "02-12-2026", "Header": "Diesel", "Amount": 60}])
    result = send(client, data, save=True).json()
    assert result["saved"], result
    assert sorted(x["department"] for x in client.get("/api/expenses").json()) == ["", "STORE & PURCHASE"]


def test_spend_by_department_and_its_headers(client):
    spend(client, 100, department="IT")
    spend(client, 50, category="Parking", department="IT")
    spend(client, 25, category="Parking", department="it")
    spend(client, 300, department="Food")
    spend(client, 7)
    summary, detail = tables(client, "spend-by-department")
    assert summary["rows"] == [["Food", 1, 300], ["IT", 3, 175], ["(not entered)", 1, 7]]
    assert summary["total"] == ["Total", 5, 482]
    assert detail["rows"] == [["Food", "Diesel", 1, 300], ["IT", "Diesel", 1, 100], ["IT", "Parking", 2, 75],
                              ["(not entered)", "Diesel", 1, 7]]
    assert detail["total"] == ["Total", "", 5, 482]
    book = openpyxl.load_workbook(io.BytesIO(client.get("/api/reports/spend-by-department.xlsx").content))
    assert "Department" in [c.value for row in book.active.iter_rows(max_row=3) for c in row]
    assert tables(client, "expenses")[0]["columns"][-1] == "Department"
