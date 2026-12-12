"""Browser tests: the dashboard and the attendance screen."""
from test_ui import app, browser, expect, expense, pytestmark, server  # noqa: F401  fixtures


def test_mark_attendance_and_see_it_on_the_dashboard(app):
    app.add("drivers", name="Raju")
    app.add("drivers", name="Anand")
    app.go("attendance")
    raju = app.row("Raju")
    raju.get_by_role("button", name="Absent").click()
    expect(raju.get_by_role("button", name="Absent")).to_have_attribute("aria-pressed", "true")
    app.page.get_by_role("button", name="Mark the rest Present (1)").click()
    expect(app.row("Anand").get_by_role("button", name="Present")).to_have_attribute("aria-pressed", "true")
    app.go("summary")
    panel = app.page.locator(".panel", has_text="Driver attendance today")
    expect(panel).to_contain_text("Away: Raju (absent)")
    app.go("attendance")
    app.row("Raju").get_by_role("button", name="Absent").click()  # click again removes it
    expect(app.row("Raju").get_by_role("button", name="Absent")).to_have_attribute("aria-pressed", "false")


def test_dashboard_shows_spending_work_and_vehicles_for_a_day(app):
    expense(app, 250, "Raju")
    app.add("vehicles", vehicle_no="MH1", wheels="4W")
    app.add("action-plan", department="Ground", from_date="2026-12-20", four_wh=3)
    app.go("summary")
    expect(app.page.locator("h1")).to_have_text("Dashboard")
    expect(app.page.locator(".bars").first).to_contain_text("Diesel")
    expect(app.page.locator(".work")).to_contain_text("Make PO")
    vehicles = app.page.locator(".panel", has_text="Vehicles: total and allocated")
    vehicles.locator("input[type=date]").fill("2026-12-21")
    expect(vehicles.locator("tbody tr").first).to_contain_text("Short by 2")
    app.page.locator(".work").get_by_role("link", name="Make PO").click()
    expect(app.page.locator("h1")).to_have_text("Expenses")


def test_one_failed_request_keeps_the_dashboard(app):
    app.go("summary")
    app.page.route("**/api/summary?day=2026-12-23", lambda route: route.abort())
    app.page.locator(".panel", has_text="Vehicles: total").locator("input[type=date]").fill("2026-12-23")
    expect(app.page.locator(".error")).to_contain_text("Could not refresh")
    expect(app.page.locator("h1")).to_have_text("Dashboard")
    app.page.locator(".panel", has_text="Vehicles: total").locator("input[type=date]").fill("2026-12-24")
    expect(app.page.locator(".error")).to_have_count(0)


def test_marks_of_the_old_day_are_not_shown_while_loading(app):
    app.add("drivers", name="Raju")
    app.go("attendance")
    app.row("Raju").get_by_role("button", name="Present").click()
    expect(app.page.locator(".marks button[aria-pressed=true]")).to_have_count(1)
    app.page.route("**/api/attendance?date=2026-12-02", lambda route: None)  # never answers
    app.page.locator(".filters input[type=date]").fill("2026-12-02")
    expect(app.page.locator(".marks button[aria-pressed=true]")).to_have_count(0)
    expect(app.row("Raju").get_by_role("button", name="Present")).to_be_disabled()


def test_things_to_check_opens_the_checks_report(app):
    app.add("expenses", date="2026-12-01", category="Diesel", amount=10)  # fuel with no vehicle
    app.go("summary")
    app.page.locator(".work").get_by_role("link", name="Check entries").click()
    expect(app.page.get_by_role("heading", name="Checks")).to_be_visible()  # waits for the screen to switch
