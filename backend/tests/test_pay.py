import io

import openpyxl
"""Salary, hired-vehicle rent and expense categories."""
import datetime as dt

TODAY = dt.date.today()


def day(ago):
    return (TODAY - dt.timedelta(days=ago)).isoformat()


def add(client, resource, **data):
    response = client.post(f"/api/{resource}", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def account(client, kind="salary"):
    return client.get("/api/pay").json()[kind][0]


def pay(client, kind, item_id, amount, up_to=day(0), seen=None, **more):
    seen = account(client, kind)["to_pay"] if seen is None else seen
    return client.post(f"/api/pay/{kind}/{item_id}", json={"up_to": up_to, "amount": amount, "seen": seen, **more})


def mark(client, driver, ago, status="Present"):
    return client.post("/api/attendance/mark", json={"date": day(ago), "driver_ids": [driver], "status": status})


def test_monthly_salary_part_and_extra_payment(client):
    driver = add(client, "drivers", name="Navin", kind="New", salary=18000, salary_from=day(9))["id"]
    for ago, status in ((9, "Present"), (8, "Present"), (7, "Half day"), (6, "Leave"), (5, "Absent")):
        mark(client, driver, ago, status)
    row = account(client)
    assert (row["days"], row["rate"], row["to_pay"], row["unmarked"]) == (2.5, 600, 1500, 5)

    assert pay(client, "salary", driver, 1000, up_to=day(5), seen=1500, from_store=True).status_code == 201
    line = client.get("/api/expenses").json()[0]
    assert (line["category"], line["paid_to"], line["amount"], line["from_store"]) == ("Driver Salary", "Navin", 1000, True)
    assert "2.5 days" in line["particulars"]
    assert (account(client)["to_pay"], account(client)["carried"]) == (500, 500)

    # paid days are closed, and the same money cannot be paid from an old screen
    assert mark(client, driver, 9, "Absent").status_code == 409
    assert mark(client, driver, 1).status_code == 200
    assert pay(client, "salary", driver, 500, seen=1500).status_code == 409
    assert account(client)["to_pay"] == 1100

    # a later rate applies to unpaid days only; paying more is taken off next time
    client.put(f"/api/drivers/{driver}", json={"name": "Navin", "kind": "New", "salary": 24000, "salary_from": day(9)})
    assert account(client)["to_pay"] == 1300
    assert pay(client, "salary", driver, 2000).status_code == 201
    assert account(client)["to_pay"] == -700

    first, second = client.get("/api/expenses").json()
    assert client.delete(f"/api/expenses/{first['id']}").status_code == 409  # not the latest
    body = {**second, "category": "Other"}
    assert client.put(f"/api/expenses/{second['id']}", json=body).status_code == 409
    assert client.put(f"/api/expenses/{second['id']}", json={**second, "amount": 800}).status_code == 200
    assert account(client)["to_pay"] == 500
    assert client.delete(f"/api/expenses/{second['id']}").status_code == 204
    assert account(client)["to_pay"] == 1300  # its days are unpaid again, at today's rate
    assert client.delete(f"/api/drivers/{driver}").status_code == 409


def test_salary_needs_rate_and_start(client):
    driver = add(client, "drivers", name="A", kind="New")["id"]
    assert "Set the salary" in account(client)["problem"]
    client.put(f"/api/drivers/{driver}", json={"name": "A", "kind": "New", "salary": 500, "pay_basis": "Day"})
    assert "Count salary from" in account(client)["problem"]
    assert pay(client, "salary", driver, 100).status_code == 409


def test_regular_drivers_are_paid_by_the_company(client):
    driver = add(client, "drivers", name="R", salary=500, pay_basis="Day", salary_from=day(0))["id"]
    mark(client, driver, 0)
    assert client.get("/api/pay").json()["salary"] == []
    assert pay(client, "salary", driver, 500, seen=500).status_code == 409


def test_rent_counts_only_days_used(client):
    car = add(client, "vehicles", vehicle_no="MH21AA0001")["id"]
    hire = add(client, "hires", vehicle_id=car, rented_from="Sham", rent_per_day=1000, start_date=day(6))["id"]
    used = lambda ago, on=True: client.post("/api/pay/hire-days", json={"date": day(ago), "hire_id": hire, "used": on})
    assert account(client, "rent")["to_pay"] == 0
    for ago in (6, 4, 2):
        assert used(ago).status_code == 200
    assert used(7).status_code == 409 and used(-1).status_code == 409
    assert account(client, "rent")["to_pay"] == 3000
    assert pay(client, "rent", hire, 3000, up_to=day(3), seen=2000).status_code == 201
    line = client.get("/api/expenses").json()[0]
    assert (line["category"], line["paid_to"], line["vehicle_no"]) == ("Vehicle Rent", "Sham", "MH21AA0001")
    assert used(4, False).status_code == 409
    assert (account(client, "rent")["to_pay"], account(client, "rent")["days"]) == (0, 1)  # 2000 earned later, 1000 given early
    assert client.delete(f"/api/hires/{hire}").status_code == 409
    assert client.delete(f"/api/vehicles/{car}").status_code == 409
    assert client.delete(f"/api/expenses/{line['id']}").status_code == 204
    assert client.delete(f"/api/hires/{hire}").status_code == 204


def test_category_master(client):
    cats = {c["name"]: c for c in client.get("/api/expense-categories").json()}
    assert (cats["Diesel"]["unit"], cats["CNG"]["unit"], cats["Parking"]["unit"]) == ("L", "kg", "")
    assert client.get("/api/import/status").json()["empty"]  # the starting list is not "data"

    toll = add(client, "expense-categories", name="Toll")
    assert client.post("/api/expense-categories", json={"name": "toll"}).status_code == 409
    line = add(client, "expenses", date=day(0), category="Toll", amount=50)
    assert client.put(f"/api/expense-categories/{toll['id']}", json={"name": "Toll tax"}).status_code == 200
    assert client.get("/api/expenses").json()[0]["category"] == "Toll tax"
    assert client.delete(f"/api/expense-categories/{toll['id']}").status_code == 409

    off = {"name": "Toll tax", "active": False}
    assert client.put(f"/api/expense-categories/{toll['id']}", json=off).status_code == 200
    assert client.post("/api/expenses", json={"date": day(0), "category": "Toll tax", "amount": 1}).status_code == 422
    kept = {"date": day(0), "category": "Toll tax", "amount": 60}
    assert client.put(f"/api/expenses/{line['id']}", json=kept).status_code == 200

    salary = cats["Driver Salary"]
    assert client.put(f"/api/expense-categories/{salary['id']}", json={"name": "Pay"}).status_code == 409
    assert client.delete(f"/api/expense-categories/{cats['Diesel']['id']}").status_code == 409


def test_hired_month_record_and_no_double_hire(client):
    car = add(client, "vehicles", vehicle_no="MH21AA0001")["id"]
    first = add(client, "hires", vehicle_id=car, rent_per_day=1000, start_date="2026-11-30", end_date="2026-12-02")["id"]
    for date in ("2026-11-30", "2026-12-01"):
        assert client.post("/api/pay/hire-days", json={"date": date, "hire_id": first, "used": True}).status_code == 200
    assert client.get("/api/pay/hire-days?month=2026-12").json() == [{"hire_id": first, "date": "2026-12-01"}]
    assert client.get("/api/pay/hire-days?month=junk").status_code == 422
    sheet = openpyxl.load_workbook(io.BytesIO(client.get("/api/pay/hire-month.xlsx?month=2026-12").content)).active
    row = dict(zip([c.value for c in sheet[1]], [c.value for c in sheet[2]]))
    assert (row["Vehicle no."], row["1"], row["Days present"]) == ("MH21AA0001", "P", 1)
    body = {"vehicle_id": car, "rent_per_day": 900, "start_date": "2026-12-02"}
    refused = client.post("/api/hires", json=body)
    assert refused.status_code == 409 and "already hired" in refused.json()["detail"]
    second = client.post("/api/hires", json=body | {"start_date": "2026-12-03"}).json()
    assert client.put(f"/api/hires/{second['id']}", json=body).status_code == 409
    assert client.put(f"/api/hires/{second['id']}", json=body | {"start_date": "2026-12-04"}).status_code == 200
