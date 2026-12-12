"""Browser tests: vehicle search, bill date, today's date by default, and the lines of a PO."""
import datetime as dt
import re

from test_ui import app, browser, expect, pytestmark, server  # noqa: F401  fixtures


def test_expense_vehicle_list_follows_type_searches_and_registers(app):
    app.add("vehicles", wheels="4W", vehicle_no="MH01AA1111", model="Innova")
    app.add("vehicles", wheels="2W", vehicle_no="MH02BB2222", model="Activa")
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Type").select_option("2W")
    app.field("Vehicle no.").click()
    expect(app.page.locator(".picker [role=option]")).to_have_count(2)  # "none" and the two-wheeler
    expect(app.page.locator(".picker [role=option]").nth(1)).to_contain_text("MH02BB2222")
    app.field("Vehicle no.").fill("innova")  # a 4W: not offered while Type is 2W
    expect(app.page.locator(".picker")).to_contain_text("No registered vehicle matches")

    app.field("Vehicle no.").fill("MH09ZZ9999")
    app.page.get_by_role("button", name=re.compile("Register “MH09ZZ9999”")).click()
    form = app.page.get_by_role("dialog", name="Add vehicle")
    expect(form.get_by_label("Vehicle no.")).to_have_value("MH09ZZ9999")
    expect(form.get_by_label("Type")).to_have_value("2W")
    form.get_by_role("button", name="Save").click()
    expect(app.page.get_by_role("dialog", name="Add vehicle")).to_have_count(0)
    expect(app.field("Vehicle no.")).to_have_value(re.compile("^MH09ZZ9999"))  # chosen in the expense form
    assert any(v["vehicle_no"] == "MH09ZZ9999" for v in app.get("vehicles"))

    app.field("Amount ₹").fill("150")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    assert app.get("expenses")[0]["vehicle_no"] == "MH09ZZ9999"


def test_picking_a_vehicle_sets_the_type_and_typing_does_not_save_the_form(app):
    app.add("vehicles", wheels="2W", vehicle_no="MH02BB2222", model="Activa")
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Vehicle no.").click()
    app.field("Vehicle no.").fill("bb22")  # typing highlights the first match
    app.field("Vehicle no.").press("Enter")
    expect(app.field("Type")).to_have_value("2W")
    expect(app.page.get_by_role("dialog", name="Add expense")).to_be_visible()  # Enter chose, it did not save
    assert app.get("expenses") == []


def test_dates_start_as_today_but_bill_date_stays_empty(app):
    today = dt.date.today()
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    expect(app.field("Date")).to_have_value(today.strftime("%d-%m-%Y"))
    expect(app.field("Bill date")).to_have_value("")
    app.field("Amount ₹").fill("90")
    app.field("Bill date").fill("01-12-2026")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    saved = app.get("expenses")[0]
    assert saved["date"] == today.isoformat() and saved["bill_date"] == "2026-12-01"
    for page, button in (("arrivals", "+ Add arrival"), ("money", "+ Add"), ("drivers", "+ Add driver")):
        app.go(page)
        app.page.get_by_role("button", name=re.compile("^" + re.escape(button))).first.click()
        field = {"arrivals": "Arrival date", "money": "Date", "drivers": "Joined"}[page]
        expect(app.field(field)).to_have_value(today.strftime("%d-%m-%Y"))
        app.page.keyboard.press("Escape")


def test_po_lines_can_be_edited_removed_and_deleted(app):
    ids = [app.add("expenses", date="2026-12-01", category="Diesel", amount=a, paid_to=p, bill_date=b)["id"]
           for a, p, b in ((100, "Raju", "2026-11-29"), (200, "Anand", None), (300, "Kiran", None))]
    po = app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": ids}).json()
    app.go(f"po/{po['id']}")
    sheet = app.page.locator(".po-view")
    expect(sheet.locator("tr", has_text="Raju")).to_contain_text("29-11-2026")  # the bill date is shown

    sheet.locator("tr", has_text="Anand").get_by_role("button", name="Edit").click()
    app.field("Amount ₹").fill("250")
    app.page.get_by_role("button", name="Save").click()
    expect(sheet).to_contain_text("Total: ₹650")

    sheet.locator("tr", has_text="Raju").get_by_role("button", name="Remove").click()
    expect(sheet.locator("tr", has_text="Raju")).to_have_count(0)
    expect(sheet).to_contain_text("Total: ₹550")
    assert {x["id"]: x["po_id"] for x in app.get("expenses")}[ids[0]] is None  # still an expense, not billed

    sheet.locator("tr", has_text="Kiran").get_by_role("button", name="Delete").click()
    expect(sheet.locator("tr", has_text="Kiran")).to_have_count(0)
    assert ids[2] not in [x["id"] for x in app.get("expenses")]
    expect(sheet).to_contain_text("Total: ₹250")

    sheet.locator("tr", has_text="Anand").get_by_role("button", name="Remove").click()  # the last line
    expect(app.page.locator("h1").first).to_have_text("Money & Expenses")  # the PO is gone, so back to Money
    assert app.get("money-entries") == []


def test_enter_on_a_focused_vehicle_box_keeps_the_vehicle(app):
    app.add("vehicles", wheels="4W", vehicle_no="MH01AA1111", model="Innova")
    e = app.add("expenses", date="2026-12-01", category="Diesel", amount=50, vehicle_no="MH01AA1111")
    app.go("expenses")
    app.row("MH01AA1111").get_by_role("button", name="Edit").click()
    box = app.field("Vehicle no.")
    box.focus()
    box.press("Enter")  # nothing was typed or chosen: this saves the form, it does not pick another vehicle
    expect(app.page.locator("dialog")).to_have_count(0)
    assert [x for x in app.get("expenses") if x["id"] == e["id"]][0]["vehicle_no"] == "MH01AA1111"


def test_a_vehicle_can_be_registered_with_the_keyboard_only(app):
    app.add("vehicles", wheels="4W", vehicle_no="MH01AA1111")
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    box = app.field("Vehicle no.")
    box.fill("MH07ZZ0007")
    for _ in range(3):  # down to the Register button, past the single match or none
        box.press("ArrowDown")
    box.press("Enter")
    expect(app.page.get_by_role("dialog", name="Add vehicle")).to_be_visible()


def test_an_old_number_with_spaces_is_the_registered_vehicle(app):
    app.add("vehicles", wheels="2W", vehicle_no="MH12AB1234", model="Activa")
    app.add("expenses", date="2026-12-01", category="Diesel", amount=50, vehicle_no="MH 12 AB 1234", wheels="2W")
    app.go("expenses")
    app.row("MH 12 AB 1234").get_by_role("button", name="Edit").click()
    expect(app.field("Vehicle no.")).to_have_value(re.compile("^MH12AB1234 Activa"))
    expect(app.page.locator(".picker")).not_to_contain_text("not registered")


def test_changing_month_during_a_save_still_shows_the_new_month(app):
    today = dt.date.today()
    app.add("drivers", name="Raju")
    app.go("attendance")
    held = []
    app.page.route("**/api/attendance/mark", lambda route: held.append(route))
    cell = app.page.get_by_role("button", name=re.compile(f"^Raju, {today:%d-%m-%Y}"))
    cell.click()
    cell.press("P")
    app.page.get_by_role("button", name="Next month").click()
    for _ in range(100):
        if held:
            break
        app.page.wait_for_timeout(50)
    held.pop().continue_()
    app.page.wait_for_load_state("networkidle")
    app.page.wait_for_timeout(700)
    expect(app.page.locator(".month-grid tbody th", has_text="Raju")).to_have_count(1)  # not blank
    first = app.page.locator(".month-grid tbody button.cell").first
    first.click()
    first.press("L")
    expect(first).to_have_text("L")  # and it can be marked


def test_each_click_on_a_month_box_gives_the_next_mark(app):
    app.add("drivers", name="Raju")
    app.go("attendance")
    cell = app.page.get_by_role("button", name=re.compile(f"^Raju, {dt.date.today():%d-%m-%Y}"))
    for shown in ("P", "½", "L", "A", "", "P"):
        cell.click()
        expect(cell).to_have_text(shown)
    for _ in range(100):  # saved in the order clicked
        if [m["status"] for m in app.get("attendance")] == ["Present"]:
            break
        app.page.wait_for_timeout(50)
    assert [m["status"] for m in app.get("attendance")] == ["Present"]


def test_column_headings_sort_find_filter_and_name_the_action_column(app):
    for amount, header, paid in ((100, "Diesel", "Anand"), (300, "Parking", "Gate"), (200, "Diesel", "Raju")):
        app.add("expenses", date="2026-12-01", category=header, amount=amount, paid_to=paid)
    app.go("expenses")
    rows = app.page.locator("tbody tr:not(.advances tr)")
    expect(app.page.locator("thead th", has_text="Action")).to_have_count(1)
    expect(app.page.locator(".filters select")).to_have_count(0)  # the old filter bar is gone
    app.column_menu("Amount ₹").get_by_role("button", name="Largest first").click()
    expect(rows.first).to_contain_text("300")
    app.column_menu("Amount ₹").get_by_role("button", name="Smallest first").click()
    expect(rows.first).to_contain_text("100")
    app.filter_by("Header", "Diesel")
    expect(rows).to_have_count(2)
    expect(app.page.get_by_role("button", name=re.compile(r"^Header: sort and filter \(filter on\)"))).to_be_visible()
    app.filter_by("Paid to", "Raju")  # filters combine
    expect(rows).to_have_count(1)
    app.column_menu("Paid to").get_by_role("button", name="Clear this filter").click()
    expect(rows).to_have_count(2)
    app.page.get_by_role("button", name="Clear all filters").click()
    expect(rows).to_have_count(3)
    app.date_range("Date", start="2026-12-02")
    expect(app.page.get_by_text("Nothing here yet")).to_be_visible()


def test_a_long_value_list_has_a_find_box(app):
    for i in range(10):
        app.add("expenses", date="2026-12-01", category="Diesel", amount=10 + i, paid_to=f"Person {i}")
    app.go("expenses")
    panel = app.column_menu("Paid to")
    panel.get_by_label("Find in Paid to").fill("person 7")
    expect(panel.get_by_role("option")).to_have_count(2)  # "All" and the one match
    panel.get_by_role("option", name="Person 7").click()
    expect(app.page.locator("tbody tr:not(.advances tr)")).to_have_count(1)


def test_po_view_headings_filter_the_lines(app):
    ids = [app.add("expenses", date="2026-12-01", category="Diesel", amount=a, paid_to=p)["id"] for a, p in ((100, "Raju"), (200, "Anand"))]
    po = app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": ids}).json()
    app.go(f"po/{po['id']}")
    sheet = app.page.locator(".po-view")
    app.page.get_by_role("button", name=re.compile("^Paid to: sort and filter")).click()
    app.page.get_by_role("dialog").get_by_role("option", name="Anand", exact=True).click()
    expect(sheet.locator("tbody tr", has_text="Raju")).to_have_count(0)
    expect(sheet).to_contain_text("Filtered total: ₹200")


def test_money_is_one_screen_with_expenses_advances_and_pos_tabs(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=1000)
    first = app.add("expenses", date="2026-12-01", category="Diesel", amount=250, paid_to="Anand")
    app.add("expenses", date="2026-12-02", category="Diesel", amount=100, paid_to="Raju")
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": [first["id"]], "po_no": "P7"})
    app.go("money")
    expect(app.page.locator("h1")).to_have_text("Money & Expenses")
    expect(app.page.locator("nav").get_by_role("link", name="Expenses", exact=True)).to_have_count(0)  # one menu item now
    cards = app.page.locator(".cards")
    expect(cards).to_contain_text("Balance in hand")
    tabs = app.page.get_by_role("group", name="Choose screen")
    expect(tabs.get_by_role("button", name="Expenses")).to_have_attribute("aria-pressed", "true")  # opens on Expenses
    expect(app.row("Anand")).to_have_count(1)

    tabs.get_by_role("button", name="Advances").click()
    expect(app.page.locator(".advances")).to_contain_text("Advances from Store")
    assert app.page.url.endswith("#/money/advances")
    tabs.get_by_role("button", name="POs").click()
    expect(app.row("P7")).to_have_count(1)
    expect(app.page.get_by_role("button", name="+ Add PO without lines")).to_be_visible()
    app.row("P7").get_by_role("button", name="View").click()
    app.page.get_by_role("link", name="← Back to POs").click()
    expect(app.row("P7")).to_have_count(1)  # back on the POs tab

    app.page.get_by_role("button", name=re.compile("^Not billed yet")).click()  # a card opens the matching list
    expect(app.row("Raju")).to_have_count(1)
    expect(app.row("Anand")).to_have_count(0)
    expect(app.page.get_by_role("button", name="Clear all filters")).to_be_visible()


def test_old_expense_address_still_opens_money(app):
    app.go("expenses")
    expect(app.page.locator("h1")).to_have_text("Money & Expenses")
    expect(app.page.get_by_role("button", name="+ Add expense")).to_be_visible()
