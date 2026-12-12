"""Demo sessions: saving, delete protection, status and the Dashboard."""
DAY = "2026-12-10"


def add(client, resource, **data):
    response = client.post(f"/api/{resource}", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_demo_holds_its_car_and_driver(client):
    car = add(client, "vehicles", vehicle_no="MH21BF5859", model="INNOVA")
    driver = add(client, "drivers", name="NAVIN")
    demo = add(client, "demo-sessions", date=DAY, start_time="07:00", location="Lilasan Garden",
               vehicle_id=car["id"], driver_id=driver["id"])
    add(client, "attendance", date=DAY, driver_id=driver["id"], status="Absent")

    for resource, item in (("vehicles", car), ("drivers", driver)):
        refused = client.delete(f"/api/{resource}/{item['id']}")
        assert refused.status_code == 409 and "demo session" in refused.json()["detail"]

    def day():
        return client.get(f"/api/summary?day={DAY}").json()["vehicle_day"]

    assert day()["rows"][0]["guests"] == 1 and day()["rows"][0]["free"] == 0
    assert day()["trips"][0]["direction"] == "Demo"
    assert client.patch(f"/api/demo-sessions/{demo['id']}/status", json={"status": "Cancelled"}).status_code == 200
    assert day()["rows"][0]["free"] == 1 and day()["trips"] == []
    history = client.get(f"/api/history?resource=demo-sessions&record_id={demo['id']}").json()
    assert history[0]["title"] == "Lilasan Garden"


def test_absent_driver_of_a_demo_is_listed(client):
    import datetime as dt
    today = dt.date.today().isoformat()
    driver = add(client, "drivers", name="A")
    add(client, "demo-sessions", date=today, start_time="07:00", location="N5", driver_id=driver["id"])
    add(client, "attendance", date=today, driver_id=driver["id"], status="Leave")
    assert client.get("/api/summary").json()["attendance"]["clashes"] == ["A (leave): demo at N5"]
