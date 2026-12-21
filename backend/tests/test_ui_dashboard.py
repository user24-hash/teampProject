"""Browser tests: the dashboard and the attendance screen."""
import re

from test_ui import app, browser, expect, expense, pytestmark, server  # noqa: F401  fixtures


def test_mark_attendance_and_see_it_on_the_dashboard(app):
    import datetime as dt
    today = dt.date.today()
    label = today.strftime("%d-%m-%Y")
    app.add("drivers", name="Raju")
    app.add("drivers", name="Anand")
    app.go("attendance")
    raju = app.page.get_by_role("button", name=re.compile(f"^Raju, {label}"))
    raju.click()
    raju.press("A")
    expect(raju).to_have_text("A")
    app.page.get_by_role("button", name="Mark the rest Present (1)").click()
    expect(app.page.get_by_role("button", name=re.compile(f"^Anand, {label}"))).to_have_text("P")
    app.go("summary")
    panel = app.page.locator(".panel", has_text="Driver attendance today")
    expect(panel).to_contain_text("Away: Raju (absent)")
    app.go("attendance")
    raju.click()
    raju.press("Delete")  # clears the mark
    expect(raju).to_have_text("")


def test_month_grid_keys_and_arrows(app):
    import datetime as dt
    today = dt.date.today()
    label = today.strftime("%d-%m-%Y")
    app.add("drivers", name="Raju")
    app.go("attendance")
    cell = app.page.get_by_role("button", name=re.compile(f"^Raju, {label}"))
    cell.click()
    for key, shown in (("p", "P"), ("h", "½"), ("l", "L"), ("a", "A")):
        cell.press(key)
        expect(cell).to_have_text(shown)
    cell.press("ArrowLeft")
    expect(app.page.locator(".month-grid button.cell:focus")).not_to_have_attribute("aria-label", re.compile(f"{label}"))
    for _ in range(100):  # the saves go one after another; wait for the last
        if [m["status"] for m in app.get("attendance")] == ["Absent"]:
            break
        app.page.wait_for_timeout(50)
    assert [m["status"] for m in app.get("attendance")] == ["Absent"]


def test_dashboard_shows_spending_work_and_vehicles_for_a_day(app):
    expense(app, 250, "Raju")
    app.add("vehicles", vehicle_no="MH1", wheels="4W")
    app.add("departments", name="Ground")
    app.add("action-plan", department="Ground", from_date="2026-12-20", four_wh=3)
    app.go("summary")
    expect(app.page.locator("h1")).to_have_text("Dashboard")
    expect(app.page.locator(".bars").first).to_contain_text("Diesel")
    expect(app.page.locator(".work")).to_contain_text("Create PO request")
    vehicles = app.page.locator(".panel", has_text="Vehicles: total and allocated")
    vehicles.locator("input[type=date]").fill("2026-12-21")
    expect(vehicles.locator("tbody tr").first).to_contain_text("Short by 2")
    app.page.locator(".work").get_by_role("link", name="Create PO request").click()
    expect(app.page.locator("h1")).to_have_text("Money & Expenses")


def test_one_failed_request_keeps_the_dashboard(app):
    app.go("summary")
    app.page.route("**/api/summary?day=2026-12-23", lambda route: route.abort())
    app.page.locator(".panel", has_text="Vehicles: total").locator("input[type=date]").fill("2026-12-23")
    expect(app.page.locator(".error")).to_contain_text("Could not refresh")
    expect(app.page.locator("h1")).to_have_text("Dashboard")
    app.page.locator(".panel", has_text="Vehicles: total").locator("input[type=date]").fill("2026-12-24")
    expect(app.page.locator(".error")).to_have_count(0)


def test_marks_of_the_old_month_are_not_shown_while_loading(app):
    app.add("drivers", name="Raju")
    app.go("attendance")
    cell = app.page.get_by_role("button", name=re.compile(r"^Raju, "))
    cell.first.click()  # the first click gives P
    expect(app.page.locator(".month-grid button.cell.Present")).to_have_count(1)
    app.page.wait_for_load_state("networkidle")
    app.page.route("**/api/attendance?from=*", lambda route: None)  # the next month never answers
    app.page.get_by_role("button", name="Next month").click()
    expect(app.page.locator(".month-grid button.cell.Present")).to_have_count(0)
    expect(app.page.locator(".month-grid button.cell").first).to_have_attribute("aria-disabled", "true")


def test_things_to_check_opens_the_checks_report(app):
    app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=10)  # fuel with no vehicle
    app.go("summary")
    app.page.locator(".work").get_by_role("link", name="Check entries").click()
    expect(app.page.get_by_role("heading", name="Checks")).to_be_visible()  # waits for the screen to switch


def test_dashboard_spending_by_department_with_a_date_range(app):
    for name in ("IT", "Food"):
        app.add("departments", name=name)
    for day, cat, amount, dept in (("2026-12-01", "Diesel", 1000, "IT"), ("2026-12-05", "Parking", 200, "IT"),
                                   ("2026-12-05", "Diesel", 500, "Food"), ("2026-12-09", "Parking", 30, "")):
        app.add("expenses", date=day, category=cat, amount=amount, department=dept)
    app.go("summary")
    box = app.page.locator(".by-department-dash")
    bars = box.locator(".bars > div")
    expect(bars).to_have_count(3)  # all dates at first
    expect(bars.nth(0)).to_contain_text("IT₹1,200")
    expect(bars.nth(2)).to_contain_text("(not entered)₹30")
    rows = box.locator("tbody tr")
    expect(rows).to_have_count(4)
    expect(rows.nth(0)).to_contain_text("ITDiesel1₹1,000")
    expect(box.locator("tfoot")).to_contain_text("Total4₹1,730")
    box.locator("label", has_text="From").locator("input[type=text]").fill("05-12-2026")
    box.locator("label", has_text="To").locator("input[type=text]").fill("05-12-2026")
    expect(bars).to_have_count(2)
    expect(bars.nth(0)).to_contain_text("Food₹500")
    expect(bars.nth(1)).to_contain_text("IT₹200")
    expect(box.locator("tfoot")).to_contain_text("Total2₹700")
