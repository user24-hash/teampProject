"""Browser tests: changing the search or date while a save is still on its way."""
import re

from test_ui import app, browser, expect, expense, pytestmark, server  # noqa: F401  fixtures


def slow(app, pattern):
    """Holds the request back for a moment, as a slow office network would."""
    held = []
    app.page.route(pattern, lambda route: held.append(route))

    def release():
        for _ in range(100):
            if held:
                break
            app.page.wait_for_timeout(50)
        held.pop().continue_()

    return release


def test_filter_changed_during_a_save_stays_applied(app):
    expense(app, 100, "Raju")
    expense(app, 200, "Anand")
    app.go("expenses")
    release = slow(app, "**/api/expenses/*")
    app.row("Raju").get_by_role("button", name="Delete").click()
    app.page.get_by_placeholder("Search…").fill("anand")
    expect(app.page.locator("tbody tr")).to_have_count(1)
    release()
    app.page.wait_for_load_state("networkidle")
    app.page.wait_for_timeout(700)
    expect(app.page.locator("tbody tr")).to_have_count(1)
    expect(app.row("Anand")).to_have_count(1)


def test_month_changed_during_an_attendance_save(app):
    import datetime as dt
    today = dt.date.today()
    label = today.strftime("%d-%m-%Y")
    app.add("drivers", name="Raju")
    app.go("attendance")
    release = slow(app, "**/api/attendance/mark")
    cell = app.page.get_by_role("button", name=re.compile(f"^Raju, {label}"))
    cell.click()
    cell.press("P")
    expect(cell).to_have_text("P")  # shown at once, before the save is answered
    app.page.get_by_role("button", name="Previous month").click()
    release()
    app.page.wait_for_load_state("networkidle")
    app.page.wait_for_timeout(700)
    app.page.get_by_role("button", name="Next month").click()
    expect(cell).to_have_text("P")  # and it was saved
