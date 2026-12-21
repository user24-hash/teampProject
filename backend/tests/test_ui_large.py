"""Long lists draw 100 rows at a time; totals and Select all still cover every row."""
import re

from test_ui import app, browser, expect, expense, pytestmark, server  # noqa: F401


def test_long_list_and_make_po(app):
    for n in range(105):
        expense(app, 10, f"Person {n}")
    app.go("expenses")
    rows = app.page.locator("tbody tr:not(.advances tr)")
    expect(rows).to_have_count(100)
    expect(app.page.get_by_text("Showing 100 of 105 rows")).to_be_visible()
    expect(app.page.locator("tfoot")).to_contain_text("1,050")
    app.page.get_by_label("Select all rows").check()
    expect(app.page.get_by_role("button", name="Create PO request (105 lines")).to_be_visible()
    app.page.get_by_role("button", name="Show more").click()
    expect(rows).to_have_count(105)

    app.page.get_by_role("button", name=re.compile("^Create PO request")).click()
    dialog = app.page.locator("dialog")
    lines = dialog.locator(".po-lines tbody tr")
    expect(lines).to_have_count(100)
    dialog.get_by_label("Select all (105)").uncheck()
    dialog.get_by_label("Select all (105)").check()
    expect(dialog).to_contain_text("105 of 105 selected")
    dialog.get_by_role("button", name="Show more (5 left)").click()
    expect(lines).to_have_count(105)
    expect(lines.nth(104).locator("input")).to_be_checked()


def test_search_waits_for_typing_to_pause(app):
    expense(app, 1, "Anand")
    app.go("expenses")
    sent = []
    app.page.on("request", lambda r: sent.append(r.url) if "/api/expenses?q=" in r.url else None)
    app.page.get_by_placeholder("Search…").press_sequentially("anand", delay=50)
    app.page.wait_for_timeout(800)
    assert [url.split("q=")[1] for url in sent] == ["anand"]
