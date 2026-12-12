"""Screen behaviour changed by the code audit."""
from test_ui import app, browser, expect, pytestmark, server  # noqa: F401


def test_editing_an_advance_keeps_its_po_number(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=1000, po_no="REF-7")
    app.go("expenses")
    app.page.get_by_role("button", name="Advances", exact=True).click()
    app.page.locator(".advances tbody tr").get_by_role("button", name="Edit").click()
    app.page.locator("dialog").get_by_label("Note").fill("changed")
    app.page.locator("dialog").get_by_role("button", name="Save").click()
    expect(app.page.locator(".advances tbody tr")).to_contain_text("changed")
    assert app.get("money-entries")[0]["po_no"] == "REF-7"


def test_a_warning_when_the_balance_goes_below_zero(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=1000)
    app.add("money-entries", date="2026-12-02", kind="PO", amount=400)
    app.go("expenses")
    app.page.get_by_role("button", name="Advances", exact=True).click()
    app.page.locator(".advances tbody tr").get_by_role("button", name="Delete").click()
    expect(app.page.locator(".advances tbody")).to_contain_text("No advance entered yet.")
    assert any("below zero" in message for message in app.dialogs), app.dialogs
