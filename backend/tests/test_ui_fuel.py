"""Browser tests: km readings in the Vehicle Register, the tank-full tick, and the Fuel and km tab."""
import re
from test_ui import app, browser, expect, pytestmark, server  # noqa: F401  fixtures


def test_opening_km_fills_from_the_last_closing_and_km_run_is_shown(app):
    car = app.add("vehicles", wheels="4W", vehicle_no="MH21AB1111")
    app.add("vehicle-register", date="2026-12-01", person_name="Raju", vehicle_id=car["id"],
            opening_km=400, closing_km=500, time_out="09:00", time_in="11:00")
    app.go("register")
    app.page.get_by_role("button", name="+ Add register entry").click()
    app.field("Name").fill("Sumedha")
    app.choose("Vehicle", "MH21AB1111")
    expect(app.field("Opening km")).to_have_value("500")
    expect(app.page.locator("fieldset.fuel-setup")).to_contain_text("Set up fuel tracking for MH21AB1111")
    app.page.locator("fieldset.fuel-setup").get_by_label("Don't track fuel for this vehicle (hired or personal)").check()
    app.field("Closing km").fill("560")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_contain_text("taken time")  # km needs the taken time
    app.field("Taken time").fill("12:00")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    expect(app.row("Sumedha").locator("td[data-label='Km run']")).to_have_text("60")


def test_tank_full_tick_only_for_fuel(app):
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Header").select_option("Diesel")
    expect(app.page.locator("dialog").get_by_text("Tank filled to full")).to_have_count(1)
    app.field("Header").select_option("Parking")
    expect(app.page.locator("dialog").get_by_text("Tank filled to full")).to_have_count(0)


def test_fuel_and_km_tab_shows_average_and_fuel_left(app):
    car = app.add("vehicles", vehicle_no="MH21AB2222", tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    app.add("vehicles", vehicle_no="MH21AB3333")
    for day, litres in (("2026-12-01", 20), ("2026-12-03", 40)):
        app.add("expenses", date=day, category="Diesel", amount=litres * 90, qty=litres, vehicle_no="MH21AB2222", full_tank=True)
    for day, a, b, left in (("2026-12-01", 12000, 12120, 30), ("2026-12-02", 12120, 12480, 0), ("2026-12-04", 12480, 12600, 30)):
        app.add("vehicle-register", date=day, person_name="Raju", vehicle_id=car["id"], opening_km=a, closing_km=b,
                opening_fuel={"2026-12-01": 40, "2026-12-02": 30, "2026-12-04": 40}[day], closing_fuel=left,
                time_out="09:00", time_in="18:00")
    app.go("vehicles")
    app.page.get_by_role("button", name="Fuel and km").click()
    tracked = app.page.locator("table.fuel-km tbody tr", has_text="MH21AB2222")
    expect(tracked.locator("td[data-label='Average km/L (approx)']")).to_have_text("12")
    expect(tracked.locator("td[data-label='Fuel left (approx L)']")).to_have_text("30")
    expect(tracked.locator("td[data-label='Last km']")).to_have_text("12,600")
    expect(app.page.locator("table.fuel-km tbody tr", has_text="MH21AB3333").locator("td[data-label='Fuel tracked']")).to_have_text("No")


def test_dashboard_vehicle_km_and_fuel_with_search_and_dates(app):
    car = app.add("vehicles", vehicle_no="MH21AB2222", model="Bolero")
    bike = app.add("vehicles", vehicle_no="MH21XY9999", model="Activa", wheels="2W")
    for v, day, a, b in ((car, "2026-12-01", 100, 300), (car, "2026-12-02", 300, 350), (bike, "2026-12-02", 0, 40)):
        app.add("vehicle-register", date=day, person_name="Raju", vehicle_id=v["id"], opening_km=a, closing_km=b,
                time_out="09:00", time_in="18:00")
    app.go("summary")
    box = app.page.locator(".vehicle-km-fuel")
    rows = box.locator("table.km-vehicles tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text("MH21AB2222")
    expect(box.locator("table.km-vehicles tfoot")).to_contain_text("Total290")
    expect(box).to_contain_text("Search one vehicle to see its day by day figures.")
    box.get_by_label("Search vehicle").fill("bolero")
    expect(rows).to_have_count(1)
    expect(box.locator("h2").first).to_have_text("Day by day: MH21AB2222")
    expect(box.locator("h2").nth(1)).to_have_text("Trips: MH21AB2222")  # untracked vehicles have their trips too
    expect(box.locator("table.km-days tbody tr")).to_have_count(2)
    box.locator("label", has_text="From").locator("input[type=text]").fill("02-12-2026")
    expect(box.locator("table.km-days tbody tr")).to_have_count(1)
    expect(rows.nth(0).locator("td[data-label='Km run']")).to_have_text("50")



def test_fuel_left_box_only_for_a_tracked_vehicle_and_needed_with_the_closing_km(app):
    car = app.add("vehicles", vehicle_no="MH21AB4444", tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    app.add("vehicles", vehicle_no="MH21AB5555")
    app.add("vehicle-register", date="2026-12-02", person_name="Raju", vehicle_id=car["id"], opening_km=100,
            closing_km=220, opening_fuel=20, closing_fuel=10, time_out="09:00", time_in="11:00")
    app.go("register")
    app.page.get_by_role("button", name="+ Add register entry").click()
    app.field("Name").fill("Sumedha")
    app.choose("Vehicle", "MH21AB5555")
    expect(app.page.locator("dialog").get_by_text("Closing fuel (L)")).to_have_count(0)  # not set up: the set-up asks first
    app.page.locator("fieldset.fuel-setup").get_by_label("Don't track fuel for this vehicle (hired or personal)").check()
    expect(app.page.locator("dialog").get_by_text("Closing fuel (L)")).to_have_count(0)  # fuel not tracked
    app.field("Vehicle").fill("")
    app.choose("Vehicle", "MH21AB4444")
    expect(app.page.locator("dialog").get_by_text("Last closing fuel: 10 L on 02-12-2026.")).to_be_visible()
    expect(app.field("Opening fuel (L)")).to_have_value("10")
    expect(app.page.locator("dialog")).to_contain_text("On a 40 L tank, ½ ≈ 20 L.")
    app.field("Closing km").fill("300")
    app.field("Taken time").fill("12:00")
    app.field("Return time").fill("15:00")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_be_visible()  # the closing fuel is required once the vehicle is back
    assert len(app.get("vehicle-register")) == 1
    app.field("Closing fuel (L)").fill("4")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    expect(app.row("Sumedha").locator("td[data-label='Closing fuel (L)']")).to_have_text("4")


def test_expense_from_a_trip_opens_bills_and_shows_on_the_trip(app):
    car = app.add("vehicles", vehicle_no="MH21AB6666", tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    app.add("vehicle-register", date="2026-12-02", person_name="Ravi", vehicle_id=car["id"], opening_km=100,
            closing_km=220, opening_fuel=20, closing_fuel=10, time_out="09:00", time_in="11:00")
    app.go("register")
    app.row("Ravi").get_by_role("button", name="+ Expense").click()
    expect(app.field("Vehicle no.")).to_have_value("MH21AB6666")
    expect(app.field("Trip").locator("option:checked")).to_contain_text("02-12-2026 · 09:00 AM · Ravi")
    app.field("Quantity (L)").fill("20")
    app.field("Amount ₹").fill("1800")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog[aria-label='Bills']")).to_be_visible()  # the pump bill photo, straight away
    app.page.locator("dialog[aria-label='Bills']").get_by_role("button", name="Close").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    expect(app.row("Ravi").locator("td[data-label='Fuel filled (L)']")).to_have_text("20")
    expect(app.row("Ravi").locator("td[data-label='Expenses ₹']")).to_have_text("1,800")
    app.row("Ravi").locator("td[data-label='Expenses ₹']").get_by_role("button").click()
    expect(app.page.locator("dialog.modal table.trip-expenses tbody tr")).to_have_count(1)
    assert [x["trip_id"] for x in app.get("expenses")] == [app.get("vehicle-register")[0]["id"]]


def test_fuel_bill_of_a_tracked_vehicle_asks_the_trip_and_warns_without_one(app):
    car = app.add("vehicles", vehicle_no="MH21AB7777", tank_litres=40, start_fuel=20, fuel_start_date="2026-12-01")
    app.add("vehicle-register", date="2026-12-02", person_name="Ravi", vehicle_id=car["id"], opening_km=100,
            closing_km=220, opening_fuel=20, closing_fuel=10, time_out="09:00", time_in="11:00")
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Date").fill("02-12-2026")
    app.field("Vehicle no.").click()
    app.page.get_by_role("option", name=re.compile("^MH21AB7777")).first.click()
    expect(app.field("Trip").locator("option:checked")).to_contain_text("Ravi")  # the only trip that day: picked
    app.field("Trip").select_option("none")
    app.field("Quantity (L)").fill("5")
    app.field("Amount ₹").fill("450")
    app.answer = False
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_be_visible()  # the warning was refused: not saved
    assert any("not linked to a trip" in d for d in app.dialogs) and app.get("expenses") == []
    app.answer = True
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    assert [x["trip_id"] for x in app.get("expenses")] == [None]


def test_bike_first_trip_set_up_refuels_and_expected_against_actual(app):
    app.add("vehicles", vehicle_no="MH21XY1111", wheels="2W", model="Activa")
    app.go("register")
    app.page.get_by_role("button", name="+ Add register entry").click()
    app.field("Date").fill("01-12-2026")
    app.field("Name").fill("Ravi")
    app.choose("Vehicle", "MH21XY1111")
    setup = app.page.locator("fieldset.fuel-setup")
    expect(setup).to_contain_text("Set up fuel tracking for MH21XY1111")
    setup.locator("label", has_text="Tank size (L)").locator("input").fill("5")
    setup.locator("label", has_text="Expected average (km/L)").locator("input").fill("45")
    app.field("Opening km").fill("12000")
    app.field("Opening fuel (L)").fill("1")
    app.field("Taken time").fill("09:00")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    bike = next(v for v in app.get("vehicles") if v["vehicle_no"] == "MH21XY1111")
    assert (bike["tank_litres"], bike["expected_kmpl"], bike["start_fuel"], bike["fuel_start_date"]) == (5, 45, 1, "2026-12-01")
    for litres, rupees in (("0.9", "100"), ("1.8", "200")):  # two small bills on the trip
        app.row("Ravi").get_by_role("button", name="+ Expense").click()
        app.field("Header").select_option("Petrol")
        app.field("Quantity (L)").fill(litres)
        app.field("Amount ₹").fill(rupees)
        app.page.get_by_role("button", name="Save").click()
        app.page.locator("dialog[aria-label='Bills']").get_by_role("button", name="Close").click()
        expect(app.page.locator("dialog.modal")).to_have_count(0)
    app.row("Ravi").get_by_role("button", name="Edit").click()
    app.field("Closing km").fill("12120")
    app.field("Closing fuel (L)").fill("0.5")
    box = app.page.locator("div.fuel-compare")
    expect(box).to_contain_text("Km run: 12120 − 12000 = 120 km")
    expect(box).to_contain_text("Fuel used: 1 + 2.7 − 0.5 = 3.2 L")
    expect(box).to_contain_text("Expected fuel: 120 ÷ 45 = 2.67 L")
    expect(box).to_contain_text("Difference: 3.2 − 2.67 = 0.53 L more (20%)")
    expect(box).to_have_class(re.compile("bad"))
    app.field("Return time").fill("13:00")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    assert any("Save and mark the vehicle returned?" in d and "Fuel used: 1 + 2.7 − 0.5 = 3.2 L" in d for d in app.dialogs)
    summary = app.row("Ravi").locator("td[data-label='Fuel on this trip']")
    expect(summary).to_contain_text("Km run: 12120 − 12000 = 120 km")
    expect(summary).to_contain_text("Fuel used: 1 + 2.7 − 0.5 = 3.2 L")
    expect(summary).to_contain_text("Expected fuel: 120 ÷ 45 = 2.67 L")
    expect(summary).to_contain_text("Difference: 3.2 − 2.67 = 0.53 L more (20%)")
    app.go("summary")
    section = app.page.locator(".vehicle-km-fuel")
    section.get_by_label("Search vehicle").fill("activa")
    trip = section.locator("table.km-trips tbody tr")
    expect(trip).to_have_count(1)
    expect(trip.locator("td[data-label='Fuel on this trip']")).to_contain_text("Difference: 3.2 − 2.67 = 0.53 L more (20%)")


def test_edit_of_a_trip_whose_vehicle_is_not_set_up_asks_the_set_up(app):
    moped = app.add("vehicles", vehicle_no="MH213558", wheels="2W", model="TVS MOPED")
    app.add("vehicle-register", date="2026-12-11", person_name="VARUN PATIL", vehicle_id=moped["id"],
            from_place="GI", to_place="MONDHA NAKA", time_out="14:30", time_in="16:00")
    app.go("register")
    app.row("VARUN PATIL").get_by_role("button", name="Edit").click()
    setup = app.page.locator("fieldset.fuel-setup")
    expect(setup).to_contain_text("Set up fuel tracking for MH213558")
    app.field("Opening km").fill("5000")
    app.field("Closing km").fill("5040")
    app.field("Opening fuel (L)").fill("2")
    app.field("Closing fuel (L)").fill("1")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_be_visible()  # tank and expected average are still empty
    setup.locator("label", has_text="Tank size (L)").locator("input").fill("5")
    setup.locator("label", has_text="Expected average (km/L)").locator("input").fill("50")
    expect(app.page.locator("div.fuel-compare")).to_contain_text("Km run: 5040 − 5000 = 40 km")
    expect(app.page.locator("div.fuel-compare")).to_contain_text("Fuel used: 2 − 1 = 1 L")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    v = next(x for x in app.get("vehicles") if x["vehicle_no"] == "MH213558")
    assert (v["tank_litres"], v["expected_kmpl"], v["start_fuel"], v["fuel_start_date"]) == (5, 50, 2, "2026-12-11")
    assert len(app.get("vehicle-register")) == 1
    expect(app.row("VARUN PATIL").locator("td[data-label='Fuel on this trip']")).to_contain_text("Fuel used: 2 − 1 = 1 L")
    expect(app.row("VARUN PATIL").locator("td[data-label='Fuel on this trip']")).to_contain_text("Expected fuel: 40 ÷ 50 = 0.8 L")



def test_without_fuel_readings_only_the_expected_fuel_is_shown(app):
    car = app.add("vehicles", vehicle_no="MH21AB8888", tank_litres=40, expected_kmpl=12, start_fuel=20, fuel_start_date="2026-12-10")
    old = app.add("vehicle-register", date="2026-12-05", person_name="Before", vehicle_id=car["id"],
                  time_out="09:00", time_in="10:00")  # before fuel tracking started: km only
    app.go("register")
    app.row("Before").get_by_role("button", name="Edit").click()
    expect(app.page.locator("dialog").get_by_text("Opening fuel (L)")).to_have_count(0)
    app.field("Opening km").fill("1000")
    app.field("Closing km").fill("1120")
    box = app.page.locator("div.fuel-compare")
    expect(box).to_contain_text("Km run: 1120 − 1000 = 120 km")
    expect(box).to_contain_text("Expected fuel: 120 ÷ 12 = 10 L")
    expect(box).not_to_contain_text("Fuel used:")
