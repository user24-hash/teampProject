"""Bill date on expenses, and taking a line out of its PO."""
import datetime as dt


def spend(client, amount=100, **extra):
    r = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": amount, **extra})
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
    r = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 5, "bill_date": tomorrow})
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


def test_add_missing_lines_to_a_po_raises_its_total_and_notes_the_history(client):
    a, b, c = spend(client, 100), spend(client, 250), spend(client, 40)
    po = make_po(client, [a["id"]])
    r = client.post("/api/money/add-to-po", json={"po_id": po["id"], "expense_ids": [b["id"], c["id"]]})
    assert r.status_code == 200 and r.json()["amount"] == 390
    lines = {x["id"]: x for x in client.get("/api/expenses").json()}
    assert all(lines[x["id"]]["po_id"] == po["id"] for x in (a, b, c))
    assert {e["id"]: e for e in client.get("/api/money-entries").json()}[po["id"]]["amount"] == 390
    history = client.get("/api/history").json()
    text = str(history)
    assert po["po_no"] in text and "PO: (empty)" in text


def test_add_to_po_refuses_billed_missing_and_unknown(client):
    a, b = spend(client, 100), spend(client, 250)
    first = make_po(client, [a["id"]])
    second = make_po(client, [b["id"]])
    # a line that is already in a PO (even this one) is not taken again
    assert client.post("/api/money/add-to-po", json={"po_id": first["id"], "expense_ids": [b["id"]]}).status_code == 409
    assert client.post("/api/money/add-to-po", json={"po_id": first["id"], "expense_ids": [a["id"]]}).status_code == 409
    assert client.post("/api/money/add-to-po", json={"po_id": first["id"], "expense_ids": [99999]}).status_code == 404
    assert client.post("/api/money/add-to-po", json={"po_id": 99999, "expense_ids": [spend(client)["id"]]}).status_code == 404
    # nothing changed by the refusals
    totals = {e["id"]: e["amount"] for e in client.get("/api/money-entries").json()}
    assert totals[first["id"]] == 100 and totals[second["id"]] == 250


def test_add_to_po_is_all_or_nothing(client):
    a, b, c = spend(client, 100), spend(client, 250), spend(client, 40)
    po = make_po(client, [a["id"]])
    other = make_po(client, [b["id"]])
    r = client.post("/api/money/add-to-po", json={"po_id": po["id"], "expense_ids": [c["id"], b["id"]]})
    assert r.status_code == 409
    lines = {x["id"]: x for x in client.get("/api/expenses").json()}
    assert lines[c["id"]]["po_id"] is None and lines[b["id"]]["po_id"] == other["id"]
    assert {e["id"]: e for e in client.get("/api/money-entries").json()}[po["id"]]["amount"] == 100
