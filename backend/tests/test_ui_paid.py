"""Browser tests: advances on the Expenses screen and the Create PO request list."""
import re

from test_ui import app, browser, expect, expense, pytestmark, server  # noqa: F401  fixtures


def button(app, name):
    return app.page.get_by_role("button", name=name)


def test_advance_counts_expenses_by_itself(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=500)
    expense(app, 100, "Raju")
    app.add("money-entries", date="2026-12-02", kind="Advance", amount=1000)
    expense(app, 600, "Anand")
    app.go("expenses")
    expect(app.page.get_by_text("Paid from")).to_have_count(0)
    app.page.get_by_role("button", name="Advances", exact=True).click()
    box = app.page.locator(".advances")
    expect(box.locator("tbody tr")).to_have_count(2)
    box.locator("tbody tr").filter(has_text="01-12-2026").get_by_role("button", name="Show (1)").click()
    rows = app.page.locator("tbody tr:not(.advances tr)")
    expect(rows).to_have_count(1)
    button(app, "Showing one advance · show all").click()
    expect(rows).to_have_count(2)


def test_make_po_list_with_select_all(app):
    expense(app, 100, "Raju")
    expense(app, 200, "Anand")
    app.go("expenses")
    button(app, re.compile("^Create PO request")).click()
    dialog = app.page.locator("dialog")
    expect(dialog.locator(".po-lines tbody tr")).to_have_count(2)
    app.page.locator("dialog").get_by_role("button", name="Create PO request").click()
    expect(dialog).to_contain_text("Tick at least one expense")
    dialog.get_by_label("Select all (2)").check()
    expect(dialog).to_contain_text("2 of 2 selected · ₹300")
    dialog.get_by_label("Select all (2)").uncheck()
    expect(dialog).to_contain_text("0 of 2 selected")
    dialog.get_by_label("Select all (2)").check()
    app.page.locator("dialog").get_by_role("button", name="Create PO request").click()
    expect(app.row("PO-001")).to_have_count(2)
    button(app, re.compile("^Create PO request")).click()
    expect(app.page.locator("dialog")).to_contain_text("Every expense is already in a PO")


def test_phone_buttons_are_readable_and_screens_switch(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=50)
    expense(app, 80, "Raju")
    app.page.set_viewport_size({"width": 390, "height": 800})
    app.go("expenses")
    box = app.page.locator(".advances")
    expect(box).to_have_count(0)
    for place in (app.row("Raju"), box):
        if place is box:
            app.page.get_by_role("button", name="Advances", exact=True).click()
        edit = place.get_by_role("button", name="Edit").bounding_box()
        assert edit["width"] > edit["height"], edit  # not squeezed to one letter per line
