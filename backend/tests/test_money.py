def expense(client, amount, day="2026-12-01", category="Diesel", **extra):
    if category in ("Diesel", "Petrol", "CNG"):
        extra.setdefault("qty", 1)  # a fuel bill has its litres
    return client.post("/api/expenses", json={"date": day, "category": category, "amount": amount, **extra}).json()


def balance(client):
    return client.get("/api/money/balance").json()


def test_make_po_and_release(client):
    client.post("/api/money-entries", json={"date": "2026-12-01", "kind": "Advance", "amount": 1000})
    a, b = expense(client, 100), expense(client, 250)
    before = balance(client)
    assert before["balance"] == 1000 and before["unbilled"] == 350

    po = client.post("/api/money/make-po", json={"expense_ids": [a["id"], b["id"]], "po_no": "PO-1"}).json()
    after = balance(client)
    assert po["amount"] == 350
    # Billing moves money from unbilled to billed, and only then takes it off the balance.
    assert (after["billed"], after["unbilled"], after["balance"]) == (350, 0, 650)

    again = client.post("/api/money/make-po", json={"expense_ids": [a["id"]], "po_no": "PO-2"})
    assert again.status_code == 409
    assert len(client.get("/api/money-entries?kind=PO").json()) == 1

    changed = {"date": po["date"], "kind": "PO", "amount": 1, "po_no": "PO-1"}
    assert client.put(f"/api/money-entries/{po['id']}", json=changed).status_code == 409

    assert client.delete(f"/api/money-entries/{po['id']}").status_code == 204
    assert balance(client)["unbilled"] == 350


def test_editing_and_deleting_billed_lines_moves_the_po(client):
    client.post("/api/money-entries", json={"date": "2026-12-01", "kind": "Advance", "amount": 1000})
    a, b = expense(client, 100), expense(client, 250)
    client.post("/api/money/make-po", json={"expense_ids": [a["id"], b["id"]], "po_no": "PO-1"})
    po = lambda: client.get("/api/money-entries?kind=PO").json()

    edit = {"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 130}
    assert client.put(f"/api/expenses/{a['id']}", json=edit).status_code == 200
    assert po()[0]["amount"] == 380
    assert balance(client) == {"advance": 1000, "billed": 380, "unbilled": 0, "spent": 380, "balance": 620}
    assert client.delete(f"/api/expenses/{b['id']}").status_code == 204
    assert po()[0]["amount"] == 130 and balance(client)["balance"] == 870
    assert client.delete(f"/api/expenses/{a['id']}").status_code == 204
    assert po() == [] and balance(client)["balance"] == 1000  # an empty PO goes too
