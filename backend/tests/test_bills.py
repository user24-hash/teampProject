"""Bill photos kept against expenses."""
JPG = b"\xff\xd8\xff" + b"photo"


def spend(client):
    response = client.post("/api/expenses", json={"date": "2026-12-01", "category": "Diesel", "qty": 1, "amount": 100})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def send(client, expense_id, data=JPG, kind="image/jpeg"):
    return client.post(f"/api/bills/{expense_id}", content=data, headers={"Content-Type": kind})


def test_add_show_remove(client):
    line = spend(client)
    bill = send(client, line).json()["id"]
    assert client.get("/api/bills").json() == [{"id": bill, "expense_id": line}]
    assert client.get(f"/api/bills/{bill}/image").content == JPG
    assert client.delete(f"/api/bills/{bill}").status_code == 204
    assert client.get(f"/api/bills/{bill}/image").status_code == 404
    changes = [h["changes"] for h in client.get(f"/api/history?resource=expenses&record_id={line}").json()]
    assert changes[:2] == ["bill photo removed", "bill photo added"]
    assert send(client, line).json()["id"] > bill  # a number is never reused


def test_refused(client):
    line = spend(client)
    assert send(client, line, kind="text/plain").status_code == 415
    assert send(client, line, data=b"<html>").status_code == 415
    assert send(client, line, data=JPG + b"0" * (2 * 1024 * 1024)).status_code == 413
    assert send(client, 999).status_code == 404
    assert [send(client, line).status_code for _ in range(6)] == [201] * 5 + [409]


def test_deleting_the_expense_deletes_its_photos_but_deleting_the_po_does_not(client):
    line = spend(client)
    send(client, line)
    po = client.post("/api/money/make-po", json={"expense_ids": [line], "po_no": "P1"}).json()
    assert client.delete(f"/api/money-entries/{po['id']}").status_code == 204
    assert len(client.get("/api/bills").json()) == 1
    assert client.delete(f"/api/expenses/{line}").status_code == 204
    assert client.get("/api/bills").json() == []
