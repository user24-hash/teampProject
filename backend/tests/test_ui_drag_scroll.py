"""Browser tests: drag-to-scroll on wide tables (frontend/src/dragScroll.ts), for every table on every page."""
from test_ui import app, browser, expect, pytestmark, server  # noqa: F401  fixtures


def wide_register(app):
    """A narrow window and a Vehicle Register line: the list is wider than its box, so it can scroll sideways."""
    car = app.add("vehicles", vehicle_no="MH21AB9999", wheels="2W")
    app.add("vehicle-register", date="2026-12-01", person_name="Ravi Kumar", vehicle_id=car["id"], from_place="GI",
            to_place="MONDHA NAKA", time_out="09:00", time_in="10:00")
    app.page.set_viewport_size({"width": 1200, "height": 700})  # desktop (below 1101 px tables stack instead)
    app.go("register")
    box = app.page.locator(".table-wrap").first
    assert box.evaluate("b => b.scrollWidth > b.clientWidth"), "the list should be wider than its box"
    return box


def test_drag_on_the_table_scrolls_it_and_the_page_stays(app):
    box = wide_register(app)
    cell = app.page.locator("tbody td[data-label='Name']").first
    x, y = (lambda b: (b["x"] + b["width"] / 2, b["y"] + b["height"] / 2))(cell.bounding_box())
    app.page.mouse.move(x, y)
    expect(box).to_have_class(__import__("re").compile("drag-scroll"))  # the grab cursor
    app.page.mouse.down()
    app.page.mouse.move(x - 150, y, steps=10)
    app.page.mouse.up()
    assert box.evaluate("b => b.scrollLeft") >= 140
    assert app.page.evaluate("() => window.scrollX") == 0  # only the table moved
    assert app.page.evaluate("() => String(window.getSelection())") == ""  # no text got selected while dragging
    app.page.mouse.move(x, y)  # still over the table (it is the table that moved, not the mouse)
    app.page.mouse.down()
    app.page.mouse.move(x + 150, y, steps=10)
    app.page.mouse.up()
    assert box.evaluate("b => b.scrollLeft") <= 10  # and back


def test_shift_wheel_scrolls_sideways_and_controls_still_work(app):
    box = wide_register(app)
    app.page.locator("tbody td[data-label='Name']").first.hover()
    app.page.keyboard.down("Shift")
    app.page.mouse.wheel(0, 200)
    app.page.keyboard.up("Shift")
    app.page.wait_for_timeout(200)
    assert box.evaluate("b => b.scrollLeft") > 0
    app.row("Ravi Kumar").get_by_role("button", name="Edit").click()  # a button in a row still clicks
    expect(app.page.locator("dialog.modal")).to_be_visible()


def test_a_drag_does_not_tick_a_row_but_a_click_does(app):
    for amount in (100, 200):
        app.add("expenses", date="2026-12-01", category="Parking", amount=amount, paid_to="A very long name of a person")
    app.page.set_viewport_size({"width": 1200, "height": 700})
    app.go("expenses")
    app.page.get_by_role("button", name="Create PO request").click()
    dialog = app.page.locator("dialog.modal")
    row = dialog.locator(".po-lines tbody tr").first
    box = dialog.locator(".po-lines")
    if box.evaluate("b => b.scrollWidth > b.clientWidth"):
        b = row.locator("td[data-label='Paid to']").bounding_box()
        x, y = b["x"] + 20, b["y"] + b["height"] / 2
        app.page.mouse.move(x, y)
        app.page.mouse.down()
        app.page.mouse.move(x - 80, y, steps=8)
        app.page.mouse.up()
        expect(dialog).to_contain_text("0 of 2 selected")  # the drag scrolled; it did not tick the row
    row.locator("td[data-label='Paid to']").click()
    expect(dialog).to_contain_text("1 of 2 selected")  # a plain click still ticks it


def test_double_click_still_selects_text_for_copying(app):
    wide_register(app)
    app.page.locator("tbody td[data-label='Name']").first.dblclick()
    assert app.page.evaluate("() => String(window.getSelection()).trim()") in ("Ravi", "Kumar", "Ravi Kumar")
