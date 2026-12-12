"""Bill date on expenses, and taking a line out of its PO."""
import datetime as dt


def spend(client, amount=100, **extra):
    r = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "amount": amount, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def make_po(client, ids):
    r = client.post("/api/money/make-po", json={"expense_ids": ids})
    assert r.status_code == 201, r.text
    return r.json()


def test_bill_date_is_optional_and_never_filled_in(client):
    assert spend(client)["bill_date"] is None


def test_bill_date_is_saved_and_can_be_changed(client):
    x = spend(client, bill_date="2026-11-28")
    assert x["bill_date"] == "2026-11-28"
    body = {k: v for k, v in x.items() if k not in ("id", "po_id")}
    body["bill_date"] = None
    r = client.put(f"/api/expenses/{x['id']}", json=body)
    assert r.status_code == 200 and r.json()["bill_date"] is None


def test_bill_date_cannot_be_in_the_future(client):
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    r = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "amount": 5, "bill_date": tomorrow})
    assert r.status_code == 422


def test_remove_line_from_po_keeps_the_expense_and_reduces_the_po(client):
    a, b = spend(client, 100), spend(client, 250)
    po = make_po(client, [a["id"], b["id"]])
    r = client.post("/api/money/remove-from-po", json={"expense_id": a["id"]})
    assert r.status_code == 200 and r.json()["po_removed"] is False
    assert client.get("/api/expenses").json()  # still there
    again = {x["id"]: x for x in client.get("/api/expenses").json()}
    assert again[a["id"]]["po_id"] is None and again[b["id"]]["po_id"] == po["id"]
    assert {e["id"]: e for e in client.get("/api/money-entries").json()}[po["id"]]["amount"] == 250


def test_removing_the_last_line_removes_the_po(client):
    a = spend(client, 100)
    po = make_po(client, [a["id"]])
    r = client.post("/api/money/remove-from-po", json={"expense_id": a["id"]})
    assert r.json()["po_removed"] is True
    assert po["id"] not in [e["id"] for e in client.get("/api/money-entries").json()]


def test_remove_from_po_needs_a_billed_line(client):
    a = spend(client, 100)
    assert client.post("/api/money/remove-from-po", json={"expense_id": a["id"]}).status_code == 409
    assert client.post("/api/money/remove-from-po", json={"expense_id": 99999}).status_code == 404


def test_a_header_can_count_in_nos(client):
    r = client.post("/api/expense-categories", json={"name": "Tyres", "unit": "Nos", "active": True})
    assert r.status_code == 201 and r.json()["unit"] == "Nos"
    assert client.post("/api/expense-categories", json={"name": "Bad", "unit": "pcs", "active": True}).status_code == 422
    line = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Tyres", "amount": 4000, "qty": 4})
    assert line.status_code == 201 and line.json()["qty"] == 4
