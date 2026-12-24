"""Browser tests: each screen used the way a person uses it."""
import datetime as dt
import re

import openpyxl
import pytest

from test_ui import App, app, browser, expect, pytestmark, server, trip, two_cars  # noqa: F401

SAVE = "Save"


def save(app):
    app.page.get_by_role("button", name=SAVE).click()
    expect(app.page.locator("dialog")).to_have_count(0)


def open_add(app, page_name, button):
    app.go(page_name)
    app.page.get_by_role("button", name=button).click()


# (screen, add button, {field: value}, text in the new row, field to change, new value)
SCREENS = [
    ("departures", "+ Add departure", {"Guest name": "Dep Guest"}, "Dep Guest", "Remarks", "changed"),
    ("expenses", "+ Add expense", {"Date": "2026-12-01", "Quantity (L)": "1", "Amount ₹": "75", "Paid to": "Anand"}, "Anand",
     "Remarks", "changed"),
    ("money/pos", "+ Add PO without lines", {"Date": "2026-12-01", "Amount ₹": "500", "Note": "Cash"}, "Cash",
     "PO no.", "changed"),
    ("vehicles", "+ Add vehicle", {"Vehicle no.": "mh 21 xy 1234", "Model": "Bolero"}, "MH21XY1234",
     "Remarks", "changed"),
    ("drivers", "+ Add driver", {"Name": "New Man", "Salary ₹": "22000"}, "New Man", "Remarks", "changed"),
    ("plan", "+ Add department", {"Department": "IT", "Strength": "3"}, "IT", "Remarks", "changed"),
    ("plan", "+ Add location", {"Location": "N5", "Capacity": "4"}, "N5", "Capacity", "9"),
    ("departments", "+ Add department", {"Name": "Stores"}, "Stores", "Name", "Stores Deptt"),
]


@pytest.mark.parametrize("page_name, button, values, shown, field, new", SCREENS,
                         ids=[s[1].removeprefix("+ Add ") for s in SCREENS])
def test_add_edit_delete_on_screen(app, page_name, button, values, shown, field, new):
    if page_name == "plan":
        app.add("departments", name="IT")  # the Action plan picks its department from the master
    open_add(app, page_name, button)
    for label, value in values.items():
        box = app.field(label)
        box.select_option(value) if box.evaluate("e => e.tagName") == "SELECT" else box.fill(value)
    save(app)
    row = app.row(shown)
    expect(row).to_have_count(1)
    row.get_by_role("button", name="Edit").click()
    app.field(field).fill(new)
    save(app)
    expect(row).to_contain_text(new)
    row.get_by_role("button", name="Delete").click()
    expect(app.row(shown)).to_have_count(0)


def test_required_field_keeps_the_form_open(app):
    open_add(app, "drivers", "+ Add driver")
    app.page.get_by_role("button", name=SAVE).click()
    expect(app.page.locator("dialog")).to_be_visible()
    assert app.get("drivers") == []


def test_delete_can_be_cancelled(app):
    app.add("drivers", name="Stay Here")
    app.go("drivers")
    app.answer = False
    app.row("Stay Here").get_by_role("button", name="Delete").click()
    app.page.wait_for_timeout(300)
    assert len(app.get("drivers")) == 1


def test_filters_sorting_and_totals(app):
    for amount, day, category in [(300, "2026-12-03", "Petrol"), (100, "2026-12-01", "Diesel"),
                                  (200, "2026-12-02", "Diesel")]:
        app.add("expenses", date=day, category=category, amount=amount)
    app.go("expenses")
    rows, total = app.page.locator("tbody tr:not(.advances tr)"), app.page.locator("tfoot td")
    expect(rows.first).to_contain_text("03-12-2026")  # newest first
    app.page.locator("th button", has_text="Amount").click()
    expect(rows.first).to_contain_text("100")
    app.page.locator("th button", has_text="Amount").click()
    expect(rows.first).to_contain_text("300")
    app.filter_by("Header", "Diesel")
    expect(rows).to_have_count(2)
    expect(total.filter(has_text="300")).to_have_count(1)
    app.date_range("Date", start="2026-12-02")
    expect(rows).to_have_count(1)


def download(app, link):
    with app.page.expect_download() as info:
        app.page.get_by_role("link", name=link).click()
    return info.value


def test_list_downloads_follow_the_filter(app, tmp_path):
    app.add("vehicles", vehicle_no="MH1", wheels="4W")
    app.add("vehicles", vehicle_no="MH2", wheels="2W")
    app.go("vehicles")
    app.filter_by("Type", "2W")
    expect(app.page.locator("tbody tr:not(.advances tr)")).to_have_count(1)
    path = tmp_path / "v.xlsx"
    download(app, "⬇ Export to Excel").save_as(path)
    rows = list(openpyxl.load_workbook(path).active.values)
    assert len(rows) == 2 and "MH2" in rows[1]


def test_report_downloads_and_print(app):
    app.go("reports")
    assert download(app, "⬇ Export this report to Excel").suggested_filename.startswith("STH-money-by-day")
    assert download(app, "⬇ Full report (all sheets)").suggested_filename.startswith("STH-full-report")
    assert download(app, "⬇ All data (backup)").suggested_filename.startswith("STH-all-data")
    app.page.evaluate("() => { window.printed = 0; window.print = () => window.printed++ }")
    app.page.get_by_role("button", name="Print / PDF").click()
    assert app.page.evaluate("() => window.printed") == 1


def test_make_po_then_delete_it(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=1000)
    app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=250, paid_to="Anand")
    app.go("expenses")
    app.page.get_by_label("Select row").check()
    app.page.get_by_role("button", name=re.compile("Create PO request")).click()
    app.page.get_by_role("button", name="Create PO request", exact=True).click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)  # the window's own rows match "Anand" too
    expect(app.row("Anand")).to_contain_text("PO-001")
    app.go("money")
    expect(app.page.locator(".card").first).to_contain_text("₹750")
    app.go("money/pos")
    app.row("PO-001").get_by_role("button", name="Delete").click()
    expect(app.row("PO-001")).to_have_count(0)
    app.go("expenses")
    expect(app.row("Anand")).to_contain_text("Not billed")


def clipboard(app):
    """Stands in for the clipboard, so the copied text can be read."""
    app.page.add_init_script("""
        window.copied = '';
        Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => { window.copied = t } } });
    """)


def message_boxes(app):
    return app.page.locator("dialog textarea").nth(0), app.page.locator("dialog textarea").nth(1)


def test_messages_hindi_and_english(app):
    clipboard(app)
    a, _ = two_cars(app)
    car = app.get("vehicles")[0]
    trip(app, "Meera Ji", time="16:30", mode="Train", from_place="Surat", to_place="CSN Rly Station",
         guest_phone="9000000009", ticket_no="12345", vehicle_id=car["id"], driver_id=a["id"], guest_count=2)
    app.go("arrivals")
    app.row("Meera Ji").get_by_role("button", name="Message").click()
    guest, driver = message_boxes(app)
    for part in ["प्रणाम Meera Ji", "20 दिसंबर 2026", "शाम 4:30 बजे", "रेलवे स्टेशन", "MH01AA1111", "Driver A",
                 "12345", "मेहमान: 2"]:
        expect(guest).to_have_value(re.compile(re.escape(part)))
    expect(driver).to_have_value(re.compile("9000000009"))
    expect(driver).to_have_value(re.compile("👤 ड्राइवर: Driver A"))  # the driver's own name (and number) too
    app.page.get_by_role("button", name="English").click()
    expect(guest).to_have_value(re.compile("Pranaam Meera Ji"))
    expect(guest).to_have_value(re.compile(r"Sunday,? 20 December 2026, 4:30 PM"))
    expect(driver).to_have_value(re.compile("Please reach the pick-up point"))
    expect(driver).to_have_value(re.compile("👤 Driver: Driver A"))
    guest.fill("edited text")
    app.page.get_by_role("button", name="Copy").first.click()
    expect(app.page.get_by_text("Copied")).to_be_visible()
    assert app.page.evaluate("() => window.copied") == "edited text"
    link = app.page.get_by_role("link", name="Open in WhatsApp").first.get_attribute("href")
    assert link == "https://wa.me/919000000009?text=edited%20text"
    app.page.get_by_role("button", name="Close").click()
    app.row("Meera Ji").get_by_role("button", name="Message").click()
    expect(message_boxes(app)[0]).to_have_value(re.compile("Pranaam"))  # English is remembered


def test_message_says_what_is_missing(app):
    app.add("trips", direction="Departure", guest_name="No Details")
    app.go("departures")
    app.row("No Details").get_by_role("button", name="Message").click()
    expect(app.page.locator("dialog .notice")).to_contain_text("date, time, car, driver")
    expect(message_boxes(app)[0]).to_have_value(re.compile("जल्द बताया जाएगा"))
    expect(message_boxes(app)[1]).not_to_have_value(re.compile("ड्राइवर:"))  # no driver yet: no driver line


def test_message_opens_after_saving_a_trip_with_a_car(app):
    two_cars(app)
    open_add(app, "arrivals", "+ Add arrival")
    app.field("Guest name").fill("Fresh Guest")
    app.choose("Car", "MH01AA1111")
    app.page.get_by_role("button", name=SAVE).click()
    expect(app.page.get_by_role("dialog", name="Messages – Fresh Guest")).to_be_visible()


def test_copy_works_without_the_clipboard_api(app):
    """Over plain http://<pc-ip> the browser has no clipboard API; the old way must work."""
    app.page.add_init_script("""
        Object.defineProperty(navigator, 'clipboard', { value: undefined });
        document.execCommand = () => { window.usedFallback = true; return true };
    """)
    trip(app)
    app.go("arrivals")
    app.row("Guest One").get_by_role("button", name="Message").click()
    app.page.get_by_role("button", name="Copy").first.click()
    expect(app.page.get_by_text("Copied")).to_be_visible()
    assert app.page.evaluate("() => window.usedFallback")


def test_summary_cards_and_copy(app):
    clipboard(app)
    soon = dt.datetime.now() + dt.timedelta(hours=3)
    app.add("money-entries", date=dt.date.today().isoformat(), kind="Advance", amount=1500)
    app.add("trips", direction="Arrival", guest_name="Soon Guest", date=soon.date().isoformat(),
            time=soon.strftime("%H:%M"))
    app.go("summary")
    expect(app.page.locator(".card").first).to_contain_text("₹1,500")
    expect(app.row("Soon Guest")).to_contain_text("No car")
    app.page.get_by_role("button", name="Copy summary").click()
    expect(app.page.get_by_text("Copied.")).to_be_visible()
    assert "NO CAR YET" in app.page.evaluate("() => window.copied")
    app.page.get_by_role("button", name="हिंदी").click()
    app.page.get_by_role("button", name="Copy summary").click()
    expect(app.page.get_by_text("Copied.")).to_be_visible()
    assert "गाड़ी तय नहीं" in app.page.evaluate("() => window.copied")


def test_menu_reaches_every_screen(app):
    app.go("summary")
    for link, heading in [("Guest Travel", "Guest Arrivals"),
                          ("Money & Expenses", "Money & Expenses"), ("Vehicle Master", "Vehicle Master"),
                          ("Drivers Master", "Drivers Master"), ("Action Plan", "Action Plan"), ("Reports", "Reports"),
                          ("Dashboard", "Dashboard")]:
        app.page.locator("nav").get_by_role("link", name=link, exact=True).click()
        expect(app.page.locator("h1").first).to_have_text(heading)
    app.page.locator("nav").get_by_role("link", name="Guest Travel").click()
    for view, heading in [("Departures", "Guest Departures"), ("Arrivals", "Guest Arrivals")]:
        app.page.get_by_role("button", name=view, exact=True).click()
        expect(app.page.locator("h1")).to_have_text(heading)
        expect(app.page.locator("nav a.on")).to_have_text("Guest Travel")
    app.go("no-such-page")
    expect(app.page.locator("h1")).to_have_text("Dashboard")


def test_server_down_is_explained(app):
    app.go("summary")
    app.page.route("**/api/**", lambda route: route.abort())
    app.page.locator("nav").get_by_role("link", name="Vehicle Master", exact=True).click()
    expect(app.page.locator(".error")).to_contain_text("Cannot reach the server")


def test_two_people_see_each_others_changes(app, browser, server):
    other = browser.new_context()
    second = App(other.new_page(), server)
    app.add("drivers", name="Shared Driver")
    second.go("drivers")
    expect(second.row("Shared Driver")).to_have_count(1)
    second.row("Shared Driver").get_by_role("button", name="Delete").click()
    expect(second.row("Shared Driver")).to_have_count(0)
    app.go("drivers")
    expect(app.row("Shared Driver")).to_have_count(0)
    other.close()


def test_billed_expense_can_be_edited_and_deleted_with_history(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=1000)
    a = app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=100, paid_to="Anand")
    b = app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=50, paid_to="Sham")
    assert app.page.request.post(f"{app.url}/api/money/make-po",
                                 data={"expense_ids": [a["id"], b["id"]], "po_no": "PO-5"}).ok
    app.go("expenses")
    app.row("Anand").get_by_role("button", name="Edit").click()
    expect(app.page.locator("dialog .notice")).to_contain_text("in PO PO-5")
    app.field("Amount ₹").fill("120")
    save(app)
    assert app.get("money-entries?kind=PO")[0]["amount"] == 170
    app.row("Sham").get_by_role("button", name="Delete").click()
    expect(app.row("Sham")).to_have_count(0)
    assert "PO PO-5" in app.dialogs[-1] and "₹50" in app.dialogs[-1]
    assert app.get("money-entries?kind=PO")[0]["amount"] == 120
    app.go("history")
    expect(app.row("Sham").filter(has_text="Deleted")).to_have_count(1)
    expect(app.page.locator("tbody")).to_contain_text("amount: 100 → 120")
    app.page.get_by_label("Search history").fill("deleted")
    expect(app.page.locator("tbody tr:not(.advances tr)")).to_have_count(1)
    assert download(app, "⬇ Export to Excel").suggested_filename.startswith("history-")


def test_history_button_shows_the_edits_of_that_entry(app):
    app.add("drivers", name="Raju")
    app.go("drivers")
    app.row("Raju").get_by_role("button", name="Edit").click()
    app.field("Contact no.").fill("9000000001")
    save(app)
    app.row("Raju").get_by_role("button", name="History").click()
    dialog = app.page.locator("dialog")
    expect(dialog).to_contain_text("phone: (empty) → 9000000001")
    expect(dialog.locator("li")).to_have_count(2)  # added, edited


def test_po_breakdown_and_bill_photo(app, tmp_path):
    line = app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=500, paid_to="Pump")
    app.add("expenses", date="2026-12-02", category="Repair & Maint", amount=40)
    other = app.get("expenses")[1]
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": [line["id"], other["id"]], "po_no": "P7"})
    photo = tmp_path / "bill.png"
    app.go("expenses")
    app.page.screenshot(path=str(photo))
    app.row("Pump").get_by_role("button", name="Bills").click()
    app.page.get_by_label("Add bill photo").set_input_files(str(photo))
    expect(app.page.get_by_role("img", name="Bill photo 1")).to_be_visible()
    app.page.get_by_role("button", name="Close").click()
    expect(app.row("Pump").get_by_role("button", name="Bills (1)")).to_be_visible()

    app.go("money/pos")
    app.row("P7").get_by_role("button", name="View").click()
    expect(app.page.locator("h1.screen-only")).to_have_text("PO P7")
    expect(app.page.locator(".by-category tfoot")).to_contain_text("₹540")
    expect(app.page.locator(".by-category tbody tr").filter(has_text="Repair & Maint")).to_contain_text("₹40 average")
    app.page.evaluate("() => { window.printed = 0; window.print = () => window.printed++ }")
    app.page.emulate_media(media="print")
    app.page.locator("button", has_text=re.compile("^Print PO$")).evaluate("b => b.click()")
    expect(app.page.locator(".po-bill")).to_be_hidden()
    app.page.locator("button", has_text="Print PO with bills (1)").evaluate("b => b.click()")
    app.page.wait_for_function("() => window.printed === 2")
    expect(app.page.locator(".po-bill")).to_be_visible()
    # on paper there is no PO number, only the request heading
    expect(app.page.locator("h1.print-title")).to_have_text("Logistic PO Request")
    expect(app.page.locator("h1.print-title")).to_be_visible()
    assert "P7" not in app.page.locator("main").inner_text()


def test_expense_filters_and_grouped_print(app):
    app.add("expenses", date="2026-12-01", category="Diesel", amount=500, paid_to="Pump", qty=5)
    app.add("expenses", date="2026-12-02", category="Repair & Maint", amount=40, paid_to="Gate")
    app.add("expenses", date="2026-12-03", category="Diesel", qty=1, amount=700, paid_to="Depot")
    first = app.get("expenses")[0]
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": [first["id"]], "po_no": "P7"})
    app.go("expenses")
    rows = app.page.locator("tbody tr:not(.advances tr)")
    app.filter_by("Amount ₹", "700")
    expect(rows).to_have_count(1)
    app.page.get_by_role("button", name="Clear all filters").click()
    app.filter_by("PO", "Not billed")
    expect(rows).to_have_count(2)
    app.filter_by("Paid to", "Gate")
    expect(rows).to_have_count(1)
    app.page.get_by_role("button", name="Clear all filters").click()
    expect(rows).to_have_count(3)

    app.page.emulate_media(media="print")
    app.page.evaluate("() => window.dispatchEvent(new Event('beforeprint'))")
    sheet = app.page.locator(".print-sheet")
    expect(sheet.locator("h1")).to_have_text("Logistic PO Request")
    expect(sheet.locator(".group-head")).to_have_text(["Diesel", "Repair & Maint"])
    expect(sheet.locator(".group-total").first).to_contain_text("1,200")
    expect(sheet.locator(".grand-total")).to_contain_text("1,240")
    assert "P7" not in app.page.locator("main").inner_text()
    app.page.evaluate("() => window.dispatchEvent(new Event('afterprint'))")
    expect(sheet).to_have_count(0)


def test_vehicle_register_given_and_returned(app):
    car = app.add("vehicles", wheels="2W", vehicle_no="MH20FE2968")
    app.go("register")
    app.page.get_by_role("button", name="+ Add register entry").click()
    app.field("Name").fill("Sumedha")
    app.choose("Vehicle", "MH20FE2968")
    app.page.get_by_label("Don't track fuel for this vehicle (hired or personal)").check()  # its first trip asks the set-up
    app.page.get_by_role("button", name="Save").click()
    expect(app.row("Sumedha")).to_contain_text("Not returned")
    app.row("Sumedha").get_by_role("button", name="Edit").click()
    app.field("Return time").fill("13:15")
    app.page.get_by_role("button", name="Save").click()
    expect(app.row("Sumedha")).to_contain_text("01:15 PM")
    expect(app.row("Sumedha")).not_to_contain_text("Not returned")
    assert app.page.request.delete(f"{app.url}/api/vehicles/{car['id']}").status == 409


def test_demo_sessions_pickup_warnings_and_message(app):
    def row(place):  # by its own location: warnings on other rows name it too
        own = app.page.locator("td[data-label='Event / Location']", has_text=re.compile("^" + place))
        return app.page.locator("tbody tr").filter(has=own)

    car = app.add("vehicles", vehicle_no="MH21BF5859", model="INNOVA")
    driver = app.add("drivers", name="NAVIN", phone="7620599416")
    app.go("demos")
    app.page.get_by_role("button", name="+ Add demo session").click()
    app.field("Date").fill("2026-12-10")
    app.field("Start time").fill("07:00")
    expect(app.field("Pickup time")).to_have_value("06:00")
    app.field("Event / Location").fill("Lilasan Garden")
    app.field("Lead by").fill("Kalkki Ji")
    app.field("Sampark sutra").fill("Rajesh Ji")
    app.field("Team lead person").fill("Nikhil Satalkar")
    app.field("Team lead mobile").fill("9730545447")
    app.field("Pickup place").fill("N5")
    app.choose("Vehicle", "MH21BF5859")
    app.field("Driver").select_option(str(driver["id"]))
    app.page.get_by_role("button", name="Save").click()
    expect(row("Lilasan Garden")).not_to_contain_text("Booked twice")

    row("Lilasan Garden").get_by_role("button", name="Message").click()
    expect(app.page.locator("dialog textarea").first).to_have_value(
        "DEMO\nDate - 10/12/2026\n\nEvent / Location : Lilasan Garden\nSampark Sutra : Rajesh Ji\nLead by : Kalkki Ji\nTeam lead person : Nikhil Satalkar\nMo. no : 9730545447\nPickup - N5\nTime - 06:00 AM\n"
        "MH 21 BF 5859 Innova\nDriver - Navin\nMo.no. 7620599416")
    app.page.get_by_role("button", name="Close").click()

    common = {"date": "2026-12-10", "driver_id": driver["id"]}
    app.add("demo-sessions", start_time="09:00", pickup_time="08:00", location="Two hours later", **common)
    # The same driver at the very same time is refused.
    assert app.page.request.post(f"{app.url}/api/demo-sessions", data={"start_time": "06:00", "location": "Clash", **common}).status == 409
    app.add("demo-sessions", start_time="12:00", pickup_time="11:00", location="Far apart", **common)
    app.add("demo-sessions", start_time="17:00", location="Called off", status="Cancelled", **common)
    app.add("demo-sessions", date="2026-12-10", start_time="07:00", location="Nobody yet")
    app.page.reload()
    expect(row("Lilasan Garden")).not_to_contain_text("Booked twice")
    expect(row("Far apart")).not_to_contain_text("Booked twice")
    expect(row("Nobody yet")).to_contain_text("No driver")
    expect(row("Nobody yet").get_by_role("button", name="Message")).to_be_disabled()

    row("Called off").get_by_role("button", name="Message").click()
    text = app.page.locator("dialog textarea").first.input_value()
    assert text.startswith("DEMO CANCELLED\nDate - 10/12/2026") and "Lilasan" not in text and "Event / Location : Called off" in text and "1)" not in text
    app.page.get_by_role("button", name="Close").click()
    row("Far apart").get_by_role("button", name="Message").click()
    text = app.page.locator("dialog textarea").first.input_value()
    # only this demo: not the same driver's other demos of the day, and not numbered
    assert "Time - 11:00 AM" in text and "06:00 AM" not in text and "08:00 AM" not in text
    assert "Nikhil" not in text and "1)" not in text


def test_salary_and_rent_are_paid_into_expenses(app):
    import datetime as dt
    today = dt.date.today().isoformat()
    driver = app.add("drivers", name="Navin", kind="New", salary=600, pay_basis="Day", salary_from=today)
    app.go("attendance")
    today_box = app.page.get_by_role("button", name=re.compile(f"^Navin, {dt.date.today():%d-%m-%Y}"))
    today_box.click()
    today_box.press("P")
    expect(today_box).to_have_text("P")
    app.page.wait_for_load_state("networkidle")
    app.page.get_by_role("button", name="Salary", exact=True).click()
    expect(app.page.locator(".pay")).to_contain_text("To pay now: ₹600")
    salary = app.page.locator(".pay tbody tr").first
    expect(salary).to_contain_text("₹600")
    salary.get_by_role("button", name="Pay").click()
    expect(app.field("Amount ₹")).to_have_value("600")
    app.page.get_by_role("button", name="Pay and add expense").click()
    expect(app.page.locator(".pay tbody").nth(1)).to_contain_text("Navin")
    expect(salary).to_contain_text("₹0")

    car = app.add("vehicles", vehicle_no="MH21AA0001", from_whom="Sham")
    app.go("hires")
    app.page.get_by_role("button", name="+ Add hired vehicle").click()
    app.choose("Vehicle", "MH21AA0001")
    expect(app.field("Rented from")).to_have_value("Sham")
    app.field("Rent per day ₹").fill("900")
    app.field("Hired from").fill(today)
    app.page.get_by_role("button", name="Save").click()
    app.page.get_by_role("button", name="Month record").click()
    box = app.page.locator(".month-grid tbody td button")
    box.first.click()
    expect(box.first).to_have_text("P")
    box.first.click()
    expect(box.first).to_have_text("")
    box.first.click()
    expect(box.first).to_have_text("P")
    app.page.get_by_role("button", name="Hire and rent").click()
    rent = app.page.locator(".pay tbody tr").first
    expect(rent).to_contain_text("₹900")
    rent.get_by_role("button", name="Pay").click()
    expect(app.field("Amount ₹")).to_have_value("900")
    app.page.get_by_role("button", name="Pay and add expense").click()
    expect(app.page.locator(".pay tbody").nth(1)).to_contain_text("MH21AA0001")
    assert sorted(x["category"] for x in app.get("expenses")) == ["Driver Salary", "Vehicle Rent"]


def test_quantity_is_asked_only_for_fuel(app):
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    expect(app.field("Quantity (L)")).to_be_visible()
    app.field("Header").select_option("CNG")
    expect(app.field("Quantity (kg)")).to_be_visible()
    app.field("Header").select_option("Repair & Maint")
    expect(app.page.locator("dialog")).not_to_contain_text("Quantity")
    # the other headers are counted: Nos (Repair & Maint, Driver Salary and Vehicle Rent are fixed by the app)
    app.field("Header").select_option("Parking")
    expect(app.field("Quantity (Nos)")).to_be_visible()


def test_month_record_marks_and_closes_paid_days(app):
    import datetime as dt
    today = dt.date.today()
    label = today.strftime("%d-%m-%Y")
    driver = app.add("drivers", name="Navin", kind="New", salary=600, pay_basis="Day", salary_from=today.isoformat())
    app.add("drivers", name="Nobody", kind="New")
    app.go("attendance")
    box = app.page.get_by_label(f"Navin, {label}")
    box.click()
    box.press("H")
    expect(box).to_have_text("½")
    for _ in range(100):  # a click and a key were saved one after the other; wait for the last
        if [m["status"] for m in app.get("attendance")] == ["Half day"]:
            break
        app.page.wait_for_timeout(50)
    expect(app.page.locator(".month-grid tbody tr").filter(has_text="Navin").locator("td").last).to_have_text("0.5")
    app.page.request.post(f"{app.url}/api/pay/salary/{driver['id']}",
                          data={"up_to": today.isoformat(), "amount": 300, "seen": 300})
    app.page.get_by_role("button", name="Salary", exact=True).click()
    expect(app.page.locator(".pay .notice")).to_contain_text("Nobody: Set the salary")
    app.page.get_by_role("button", name="Month record").click()
    expect(box).to_have_attribute("aria-disabled", "true")
    box.focus()
    box.press("P")  # a paid day does not change
    expect(box).to_have_text("½")
    app.page.get_by_role("button", name="Previous month").click()
    expect(app.page.get_by_label(f"Navin, {label}")).to_have_count(0)


def test_po_summary_count_quantity_and_rate(app):
    ids = [app.add("expenses", date="2026-12-01", category=c, amount=a, **extra)["id"] for c, a, extra in (
        ("CNG", 1000, {"qty": 9.2}), ("CNG", 500, {"qty": 4.6}), ("Repair & Maint", 450, {}), ("Repair & Maint", 200, {}))]
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": ids})
    po = next(e for e in app.get("money-entries") if e["kind"] == "PO")
    app.go(f"po/{po['id']}")
    rows = app.page.locator(".by-category tbody tr")
    expect(rows.filter(has_text="CNG")).to_contain_text("13.8 kg")  # a fuel bill always has its quantity now
    expect(rows.filter(has_text="CNG")).to_contain_text("₹108.7 per kg")
    expect(rows.filter(has_text="Repair & Maint")).to_contain_text("₹325 average")


def test_vehicle_status_page(app):
    car = app.add("vehicles", vehicle_no="MH21AA0001")["id"]
    app.add("vehicles", vehicle_no="MH21AA0002")
    given = app.add("vehicles", vehicle_no="MH21AA0003", wheels="2W")["id"]
    today = dt.date.today().isoformat()
    app.add("trips", direction="Arrival", guest_name="Asha", date=today, time="10:00", vehicle_id=car)
    app.add("vehicle-register", date=today, person_name="Sumedha", vehicle_id=given)
    app.go("status")
    expect(app.row("MH21AA0001")).to_contain_text("Planned")
    expect(app.row("MH21AA0001")).to_contain_text("10:00 AM · Arrival of Asha")
    expect(app.row("MH21AA0002")).to_contain_text("Free")
    expect(app.row("MH21AA0003")).to_contain_text("With staff")
    app.page.get_by_role("button", name="Free (1)").click()
    expect(app.page.locator("tbody tr")).to_have_count(1)
    app.page.get_by_label("Type").select_option("2W")
    expect(app.page.get_by_role("button", name="All (1)")).to_be_visible()
    expect(app.page.get_by_role("button", name="Free (0)")).to_be_visible()


def test_menu_hides_and_dates_are_typed_day_first(app):
    app.go("expenses")
    app.page.get_by_role("button", name="Hide menu").click()
    expect(app.page.locator("nav a").first).to_be_hidden()
    app.page.reload()
    expect(app.page.locator("nav a").first).to_be_hidden()  # remembered
    app.page.get_by_role("button", name="Show menu").click()
    expect(app.page.locator("nav a").first).to_be_visible()

    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Date").fill("31-02-2026")  # no such day
    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
    app.field("Amount ₹").fill("5")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(1)
    app.field("Date").fill("5/12/2026")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    expect(app.page.locator("tbody")).to_contain_text("05-12-2026")
    assert app.get("expenses")[0]["date"] == "2026-12-05"


def test_register_type_filter_and_late_return_reminder(app):
    car = app.add("vehicles", vehicle_no="MH21AA0001")["id"]
    bike = app.add("vehicles", vehicle_no="MH21AA0002", wheels="2W")["id"]
    app.add("vehicle-register", date=dt.date.today().isoformat(), person_name="NoTime", vehicle_id=car)
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    assert app.add("vehicle-register", date=yesterday, person_name="Sumedha", vehicle_id=bike, time_out="09:00")["wheels"] == "2W"
    app.go("register")
    reminder = app.page.get_by_role("dialog", name="Vehicle not returned")
    expect(reminder).to_contain_text("MH21AA0002: Sumedha")
    expect(reminder).not_to_contain_text("NoTime")
    reminder.get_by_role("button", name="Remind me in 1 hour").click()
    app.page.reload()
    expect(app.row("Sumedha")).to_contain_text("2W")
    expect(reminder).to_have_count(0)

    app.filter_by("Type", "2W")
    expect(app.page.locator("tbody tr")).to_have_count(1)
    app.page.get_by_role("button", name="+ Add register entry").click()
    app.field("Type").select_option("2W")
    app.field("Vehicle").click()
    expect(app.page.locator(".picker [role=option]")).to_have_count(1)  # the two-wheeler only (Vehicle is required: no "none")
    app.page.keyboard.press("Escape")
    app.field("Type").select_option("")
    app.choose("Vehicle", "MH21AA0001")
    expect(app.field("Type")).to_have_value("4W")
    expect(app.field("Driver")).to_be_visible()
    app.field("Type").select_option("2W")
    expect(app.field("Driver")).to_have_count(0)
