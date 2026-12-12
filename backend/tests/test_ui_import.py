"""The "Start here" box: download the format, check a file, import it."""
from test_import_button import filled, good
from test_ui import app, browser, expect, pytestmark, server  # noqa: F401


def test_import_from_the_dashboard(app, tmp_path):
    page = app.page
    app.go("summary")
    start = page.locator(".panel", has_text="Start here")
    with page.expect_download() as download:
        start.get_by_role("link", name="⬇ Download blank format").click()
    assert download.value.suggested_filename == "STH blank format.xlsx"

    start.get_by_role("button", name="Import from Excel").click()
    dialog = page.locator("dialog")
    import_button = dialog.get_by_role("button", name="Import", exact=True)
    expect(import_button).to_be_disabled()

    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(filled(Drivers=[{"Contact no.": "9"}]))
    dialog.locator("input[type=file]").set_input_files(bad)
    dialog.get_by_role("button", name="Check file").click()
    expect(dialog).to_contain_text("Drivers, row 2: Name is required.")
    expect(import_button).to_be_disabled()
    page.keyboard.press("Escape")  # still works after a button was greyed out
    expect(dialog).to_have_count(0)
    start.get_by_role("button", name="Import from Excel").click()

    fine = tmp_path / "fine.xlsx"
    fine.write_bytes(filled(**good()))
    dialog.locator("input[type=file]").set_input_files(fine)
    dialog.get_by_role("button", name="Check file").click()
    expect(dialog).to_contain_text("Nothing is saved yet")
    expect(dialog).to_contain_text("Balance in hand ₹9,300")
    assert app.get("drivers") == []

    import_button.click()
    expect(dialog).to_contain_text("Imported.")
    dialog.get_by_role("button", name="Done").click()
    expect(page.locator(".card", has_text="Balance in hand")).to_contain_text("₹9,300")
    expect(page.locator(".panel", has_text="Start here")).to_have_count(0)
    assert not app.errors
