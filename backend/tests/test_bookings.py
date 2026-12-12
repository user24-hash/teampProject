import datetime as dt

from test_features import add

DAY = "2026-12-20"


def test_vehicle_and_driver_cannot_be_booked_twice(client):
    car, other = (add(client, "vehicles", vehicle_no=n)["id"] for n in ("MH1", "MH2"))
    ram, sham = (add(client, "drivers", name=n)["id"] for n in ("Ram", "Sham"))

    def trip(guest, direction="Arrival", time="10:00", vehicle=car, driver=ram, **extra):
        return client.post("/api/trips", json={"guest_name": guest, "direction": direction, "date": DAY, "time": time,
                                               "vehicle_id": vehicle, "driver_id": driver, **extra})

    demo = {"date": DAY, "start_time": "10:00", "location": "Hall", "vehicle_id": car}
    first = trip("A")
    assert first.status_code == 201
    refused = client.post("/api/demo-sessions", json=demo)
    assert refused.json()["detail"] == "Not saved: MH1 is already booked on 20-12-2026 at 10:00 for the arrival of A."
    assert trip("B", "Departure").status_code == 409
    assert "Ram is already booked" in trip("B", vehicle=other).json()["detail"]  # the driver alone
    assert trip("B", driver=sham).status_code == 409  # one car cannot have two drivers at once
    assert trip("No time", time=None).status_code == 409
    assert trip("Same train").status_code == 201
    assert trip("Later", time="10:30").status_code == 201  # no time buffer
    assert trip("Cancelled one", "Departure", status="Cancelled").status_code == 201
    assert client.post("/api/demo-sessions", json=demo | {"start_time": "12:00"}).status_code == 201

    late = trip("Moved", "Departure", time="15:00").json()
    body = {**late, "time": "10:00"}
    assert client.put(f"/api/trips/{late['id']}", json=body).status_code == 409
    assert client.put(f"/api/trips/{late['id']}", json={**late, "remarks": "x"}).status_code == 200
    status = lambda value: client.patch(f"/api/trips/{late['id']}/status", json={"status": value}).status_code
    assert status("Cancelled") == 200
    assert client.put(f"/api/trips/{late['id']}", json=body | {"status": "Cancelled"}).status_code == 200
    assert status("Pending") == 409  # bringing it back would clash


def test_vehicle_with_staff_cannot_be_booked_until_returned(client):
    car = add(client, "vehicles", vehicle_no="MH1")["id"]
    given = add(client, "vehicle-register", date=DAY, person_name="Sumedha", vehicle_id=car)
    body = {"guest_name": "A", "direction": "Arrival", "date": "2026-12-21", "vehicle_id": car}
    refused = client.post("/api/trips", json=body)
    assert refused.status_code == 409 and "is with Sumedha since 20-12-2026" in refused.json()["detail"]
    assert client.post("/api/trips", json=body | {"date": "2026-12-19"}).status_code == 201  # before it was given
    assert client.put(f"/api/vehicle-register/{given['id']}", json=given | {"time_in": "18:00"}).status_code == 200
    assert client.post("/api/trips", json=body).status_code == 201


def test_register_refuses_a_vehicle_that_is_taken(client):
    car = add(client, "vehicles", vehicle_no="MH1")["id"]
    today = dt.date.today()
    line = {"date": today.isoformat(), "person_name": "Sumedha", "vehicle_id": car}
    trip = add(client, "trips", direction="Arrival", guest_name="A", date=today.isoformat(), vehicle_id=car)
    refused = client.post("/api/vehicle-register", json=line)
    assert refused.status_code == 409 and "is booked on" in refused.json()["detail"]
    assert client.patch(f"/api/trips/{trip['id']}/status", json={"status": "Done"}).status_code == 200
    # A booking on a later day does not stop it being given today.
    add(client, "trips", direction="Arrival", guest_name="B", date=(today + dt.timedelta(days=5)).isoformat(), vehicle_id=car)
    given = add(client, "vehicle-register", **line)
    again = client.post("/api/vehicle-register", json=line | {"person_name": "Ravi"})
    assert again.status_code == 409 and "is with Sumedha" in again.json()["detail"]
    # A finished line is only a record, and the open line can still be edited and closed.
    assert client.post("/api/vehicle-register", json=line | {"person_name": "Ravi", "time_in": "09:00"}).status_code == 201
    url = f"/api/vehicle-register/{given['id']}"
    assert client.put(url, json=given | {"remarks": "x"}).status_code == 200
    assert client.put(url, json=given | {"time_in": "18:00"}).status_code == 200
    assert client.post("/api/vehicle-register", json=line | {"person_name": "Ravi"}).status_code == 201


def test_driver_given_with_a_four_wheeler_is_taken_too(client):
    car, other = (add(client, "vehicles", vehicle_no=n)["id"] for n in ("MH1", "MH2"))
    bike = add(client, "vehicles", vehicle_no="MH3", wheels="2W")["id"]
    ram = add(client, "drivers", name="Ram")["id"]
    assert add(client, "vehicle-register", date=DAY, person_name="B", vehicle_id=bike, driver_id=ram)["driver_id"] is None
    add(client, "vehicle-register", date=DAY, person_name="Sumedha", vehicle_id=car, driver_id=ram)
    trip = {"guest_name": "A", "direction": "Arrival", "date": DAY, "vehicle_id": other, "driver_id": ram}
    assert "Ram is with Sumedha" in client.post("/api/trips", json=trip).json()["detail"]
    again = client.post("/api/vehicle-register", json={"date": DAY, "person_name": "C", "vehicle_id": other, "driver_id": ram})
    assert "Ram is with Sumedha" in again.json()["detail"]
    assert client.delete(f"/api/drivers/{ram}").status_code == 409
