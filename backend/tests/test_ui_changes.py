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
    expect(app.page.locator(".picker")).to_contain_text("is not in the Vehicle Master. It is saved as typed.")

    app.field("Vehicle no.").fill("MH09ZZ9999")
    app.page.get_by_role("button", name=re.compile("Register “MH09ZZ9999”")).click()
    form = app.page.get_by_role("dialog", name="Add vehicle")
    expect(form.get_by_label("Vehicle no.")).to_have_value("MH09ZZ9999")
    expect(form.locator("label", has=app.page.locator("span", has_text="Type")).locator("select")).to_have_value("2W")
    form.get_by_role("button", name="Save").click()
    expect(app.page.get_by_role("dialog", name="Add vehicle")).to_have_count(0)
    expect(app.field("Vehicle no.")).to_have_value(re.compile("^MH09ZZ9999"))  # chosen in the expense form
    assert any(v["vehicle_no"] == "MH09ZZ9999" for v in app.get("vehicles"))

    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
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
    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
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
    ids = [app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=a, paid_to=p, bill_date=b)["id"]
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
    e = app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=50, vehicle_no="MH01AA1111")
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
    app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=50, vehicle_no="MH 12 AB 1234", wheels="2W")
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
        app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=10 + i, paid_to=f"Person {i}")
    app.go("expenses")
    panel = app.column_menu("Paid to")
    panel.get_by_label("Find in Paid to").fill("person 7")
    expect(panel.get_by_role("option")).to_have_count(2)  # "All" and the one match
    panel.get_by_role("option", name="Person 7").click()
    expect(app.page.locator("tbody tr:not(.advances tr)")).to_have_count(1)


def test_po_view_headings_filter_the_lines(app):
    ids = [app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=a, paid_to=p)["id"] for a, p in ((100, "Raju"), (200, "Anand"))]
    po = app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": ids}).json()
    app.go(f"po/{po['id']}")
    sheet = app.page.locator(".po-view")
    app.page.get_by_role("button", name=re.compile("^Paid to: sort and filter")).click()
    app.page.get_by_role("dialog").get_by_role("option", name="Anand", exact=True).click()
    expect(sheet.locator("tbody tr", has_text="Raju")).to_have_count(0)
    expect(sheet).to_contain_text("Filtered total: ₹200")


def test_money_is_one_screen_with_expenses_advances_and_pos_tabs(app):
    app.add("money-entries", date="2026-12-01", kind="Advance", amount=1000)
    first = app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=250, paid_to="Anand")
    app.add("expenses", date="2026-12-02", category="Diesel", qty=1, amount=100, paid_to="Raju")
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


def test_contacts_api_lists_names_with_phones_most_recent_last(app):
    app.add("drivers", name="RAM", phone="98765 43210")
    app.add("trips", guest_name="Ajay Aghoa", guest_phone="7823024236", direction="Arrival", date="2026-12-12")
    app.add("trips", guest_name="Ajay Aghoa", guest_phone="7823024236", direction="Arrival", date="2026-12-13")  # same: once
    app.add("expenses", date="2026-12-12", category="Diesel", qty=1, amount=10, paid_to="Pump", phone="")  # no phone: left out
    names = [(c["name"], c["phone"]) for c in app.get("contacts")]
    assert names == [("RAM", "98765 43210"), ("Ajay Aghoa", "7823024236")]


def test_demo_message_heading_group_buttons_and_event_name(app):
    today = dt.date.today()
    driver = app.add("drivers", name="LAXMAN", phone="7020172865")
    app.add("trips", guest_name="Sunil Lead", guest_phone="9000000001", direction="Arrival", date=today.isoformat())
    for day, event in [(today, "Demo"), (today + dt.timedelta(days=1), "Camp"), (today + dt.timedelta(days=5), "Demo")]:
        app.add("demo-sessions", date=day.isoformat(), start_time="08:00", pickup_time="06:00", location=f"Place {event} {day:%d}",
                event_type=event, lead_by="Sunil Lead", team_person="Ajay Aghoa", team_phone="7823024236", driver_id=driver["id"])
    app.go("demos")

    def message(place):
        own = app.page.locator("td[data-label='Event / Location']", has_text=re.compile("^" + place))
        app.page.locator("tbody tr").filter(has=own).get_by_role("button", name="Message").click()
        return app.page.locator("dialog textarea").first.input_value()

    assert message(f"Place Demo {today:%d}").startswith(f"DEMO\nTODAY\nDate - {today:%d/%m/%Y}\n")
    app.page.get_by_role("button", name="Close").click()
    tomorrow = today + dt.timedelta(days=1)
    assert message(f"Place Camp {tomorrow:%d}").startswith(f"CAMP\nTOMORROW\nDate - {tomorrow:%d/%m/%Y}\n")
    app.page.get_by_role("button", name="Close").click()
    later = today + dt.timedelta(days=5)
    assert message(f"Place Demo {later:%d}").startswith(f"DEMO\nDate - {later:%d/%m/%Y}\n")

    # the driver and the group get the same text, and every line is one of this demo's own boxes
    nl = chr(10)
    expect(app.page.get_by_label("Group message")).to_have_value(re.compile("^DEMO" + nl + "Date - "))
    group = app.page.get_by_label("Group message").input_value()
    assert group == app.page.locator("dialog textarea").first.input_value()
    assert "Lead by : Sunil Lead" in group and "Team lead person : Ajay Aghoa" in group and "Mo. no : 7823024236" in group
    assert "Sampark Sutra" not in group  # that box was left empty on this demo: no line
    # one button, for the team lead person, with the mobile typed on the demo; none for Sampal Sutar or the lead
    team = app.page.get_by_role("link", name="WhatsApp Ajay Aghoa")
    assert "wa.me/917823024236" in team.get_attribute("href")
    expect(app.page.get_by_text("Sampal Sutar")).to_have_count(0)
    expect(app.page.get_by_role("link", name=re.compile("^WhatsApp "))).to_have_count(1)  # the driver box has its own "Open in WhatsApp"


def test_message_lines_come_only_from_the_demo_boxes(app):
    today = dt.date.today().isoformat()
    driver = app.add("drivers", name="LAXMAN KOLHE", phone="7020172865")
    car = app.add("vehicles", vehicle_no="MH21BV5248", model="BOLERO")
    # a number saved elsewhere for the same name must not appear: only what is typed on the demo counts
    app.add("trips", guest_name="Kalkiji", guest_phone="9000000009", direction="Arrival", date=today)
    app.add("demo-sessions", date=today, start_time="06:00", pickup_time="06:00", location="Full", sampark_sutra="Sampark Person",
            lead_by="Kalkiji", team_person="Ajay Aghoa", team_phone="7823024236", pickup_place="C2",
            vehicle_id=car["id"], driver_id=driver["id"])
    app.add("demo-sessions", date=today, start_time="09:00", pickup_time="09:00", location="Bare", driver_id=driver["id"])
    app.go("demos")

    def message(place):
        own = app.page.locator("td[data-label='Event / Location']", has_text=re.compile("^" + place))
        app.page.locator("tbody tr").filter(has=own).get_by_role("button", name="Message").click()
        return app.page.locator("dialog textarea").first.input_value()

    nl = chr(10)
    full = message("Full")
    assert full.split(nl + nl, 1)[1] == nl.join([
        "Event / Location : Full", "Sampark Sutra : Sampark Person", "Lead by : Kalkiji", "Team lead person : Ajay Aghoa", "Mo. no : 7823024236",
        "Pickup - C2", "Time - 06:00 AM", "MH 21 BV 5248 Bolero", "Driver - Laxman Kolhe", "Mo.no. 7020172865"])
    assert "9000000009" not in full
    app.page.get_by_role("button", name="Close").click()
    bare = message("Bare")
    for label in ("Sampark Sutra", "Lead by", "Team lead person", "Mo. no :", "Pickup"):
        assert label not in bare
    assert "Event / Location : Bare" in bare and "Full" not in bare  # its own place only
    assert "Time - 09:00 AM" in bare and "Driver - Laxman Kolhe" in bare
    expect(app.page.get_by_role("button", name="WhatsApp team lead person")).to_be_disabled()  # no Team lead mobile on this demo


def test_phone_and_name_fill_each_other_but_never_overwrite_typed_values(app):
    app.add("trips", guest_name="Ajay Aghoa", guest_phone="7823024236", direction="Arrival", date="2026-12-01")
    app.add("trips", guest_name="Ajay Aghoa", guest_phone="9999900000", direction="Arrival", date="2026-12-02")  # the newer number
    app.add("drivers", name="Laxman Kolhe", phone="7020172865")
    app.go("arrivals")
    with app.page.expect_response("**/api/contacts"):  # the form fills from what the server lists
        app.page.get_by_role("button", name="+ Add arrival").click()
    app.field("Guest name").fill("ajay  aghoa")
    expect(app.field("Guest phone")).to_have_value("9999900000")
    app.field("Guest name").fill("Ajay Aghoa K")  # not a known name any more: what the form filled goes
    expect(app.field("Guest phone")).to_have_value("")
    app.field("Guest name").fill("Ajay Aghoa")
    app.field("Guest phone").fill("1234567890")  # typed by hand: stays
    app.field("Guest name").fill("Laxman Kolhe")
    expect(app.field("Guest phone")).to_have_value("1234567890")
    app.field("Guest name").fill("")
    app.field("Guest phone").fill("+91 70201-72865")  # a known number brings the known name
    expect(app.field("Guest name")).to_have_value("Laxman Kolhe")
    app.field("Guest name").fill("Someone Else")  # and the name can still be changed
    expect(app.field("Guest name")).to_have_value("Someone Else")
    expect(app.field("Guest phone")).to_have_value("+91 70201-72865")


def test_autofill_in_expenses_and_demo_forms(app):
    app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=10, paid_to="Shree Pump", phone="9822000111")
    app.add("demo-sessions", date="2026-12-01", start_time="08:00", location="Old", team_person="Nikhil", team_phone="9730545447")
    app.go("expenses")
    with app.page.expect_response("**/api/contacts"):
        app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Paid to").fill("Shree Pump")
    expect(app.field("Contact no.")).to_have_value("9822000111")
    app.page.get_by_role("button", name="Close").click()
    app.go("demos")
    with app.page.expect_response("**/api/contacts"):
        app.page.get_by_role("button", name="+ Add demo session").click()
    app.field("Team lead mobile").fill("97305 45447")
    expect(app.field("Team lead person")).to_have_value("Nikhil")


def test_each_message_is_about_its_own_demo_only(app):
    today = dt.date.today().isoformat()
    driver = app.add("drivers", name="LAXMAN", phone="7020172865")
    for place, person, at in [("Kalkiji hall", "Ajay Aghoa", "08:00"), ("Chaitanyaji hall", "Devidas Patil", "10:00")]:
        app.add("demo-sessions", date=today, start_time=at, pickup_time=at, location=place, team_person=person,
                team_phone="9000000000", driver_id=driver["id"])
    app.go("demos")
    for place, mine, other in [("Kalkiji hall", "Ajay Aghoa", "Devidas"), ("Chaitanyaji hall", "Devidas Patil", "Ajay")]:
        own = app.page.locator("td[data-label='Event / Location']", has_text=re.compile("^" + place))
        app.page.locator("tbody tr").filter(has=own).get_by_role("button", name="Message").click()
        boxes = app.page.locator("dialog textarea")
        assert boxes.count() == 2  # driver and group
        for i in range(2):
            text = boxes.nth(i).input_value()
            assert mine in text and other not in text and "1)" not in text and "2)" not in text
        app.page.get_by_role("button", name="Close").click()


def test_contacts_skip_numbers_that_are_too_short(app):
    app.add("drivers", name="RAM", phone="98765 43210")
    app.add("expenses", date="2026-12-12", category="Diesel", qty=1, amount=10, paid_to="RAM", phone="956565")  # newer, but a typo
    assert [(c["name"], c["phone"]) for c in app.get("contacts")] == [("RAM", "98765 43210")]


def test_each_header_group_ends_with_its_own_summary_and_the_bottom_table_stays(app):
    ids = [app.add("expenses", date=d, category=c, amount=a, qty=q, paid_to=p)["id"] for d, c, a, q, p in (
        ("2026-12-01", "Diesel", 1000, 10, "A"), ("2026-12-02", "Diesel", 2000, 20, "B"), ("2026-12-02", "Parking", 40, None, "Gate"))]
    po = app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": ids}).json()
    app.go(f"po/{po['id']}")
    summaries = app.page.locator(".grouped .group-summary")
    expect(summaries).to_have_count(2)
    expect(summaries.nth(0)).to_contain_text("Count 2")
    expect(summaries.nth(0)).to_contain_text("Quantity 30 L")
    expect(summaries.nth(0)).to_contain_text("₹3,000")
    expect(summaries.nth(0)).to_contain_text("₹100 per L")
    expect(summaries.nth(1)).to_contain_text("Count 1")
    expect(summaries.nth(1)).to_contain_text("₹40 average")  # no quantity typed: the average per entry
    expect(summaries.nth(1)).to_contain_text("(1 without quantity)")  # Parking is counted (Nos); no quantity was typed
    # each summary comes right after its own group total, and "Total by header" is still at the bottom
    expect(app.page.locator(".grouped tr.group-total + tr.group-summary")).to_have_count(2)
    expect(app.page.locator(".by-category tbody tr")).to_have_count(2)
    # a filter from a column heading changes the groups' summaries too
    app.filter_by("Paid to", "A")
    expect(app.page.locator(".grouped .group-summary")).to_have_count(1)
    expect(app.page.locator(".grouped .group-summary")).to_contain_text("Count 1")


def test_times_are_typed_with_am_pm_the_same_on_every_computer(app):
    app.go("demos")
    app.page.get_by_role("button", name="+ Add demo session").click()

    def period(label):
        span = app.page.locator("span", has_text=re.compile("^" + label + r"( \*)?$"))
        return app.page.locator("dialog label").filter(has=span).get_by_label("AM or PM")

    expect(app.page.locator("dialog input[type=time]")).to_have_count(0)  # no browser time box: its look follows Windows
    app.field("Start time").fill("6:30")  # typed digit by digit it is not rewritten under the cursor
    expect(app.field("Start time")).to_have_value("6:30")
    app.field("Start time").blur()
    expect(app.field("Start time")).to_have_value("06:30")
    expect(period("Start time")).to_have_value("AM")
    expect(app.field("Pickup time")).to_have_value("05:30")  # an hour before
    period("Start time").select_option("PM")
    expect(app.field("Pickup time")).to_have_value("05:30")
    expect(period("Pickup time")).to_have_value("PM")
    app.field("Start time").fill("18:45")  # 24-hour typing still means 06:45 PM
    app.field("Start time").blur()
    expect(app.field("Start time")).to_have_value("06:45")
    expect(period("Start time")).to_have_value("PM")
    app.field("Start time").fill("99:99")
    app.field("Event / Location").fill("Hall")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(1)  # not a time: not saved
    app.field("Start time").fill("6:45")
    period("Start time").select_option("PM")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    saved = [d for d in app.get("demo-sessions") if d["location"] == "Hall"][0]
    assert saved["start_time"].startswith("18:45") and saved["pickup_time"].startswith("17:45")


def test_expense_vehicle_can_be_any_number_not_only_a_registered_one(app):
    app.add("vehicles", wheels="2W", vehicle_no="MH12AB1234", model="Activa")
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Vehicle no.").fill("mh21-3150")  # nowhere in the Vehicle Master: saved as typed, capitals
    expect(app.page.locator(".picker")).to_contain_text("is not in the Vehicle Master")
    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
    app.field("Amount ₹").fill("200")
    app.field("Amount ₹").press("Enter")  # Enter saves; it does not open the Register form
    expect(app.page.locator("dialog")).to_have_count(0)
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Vehicle no.").fill("MH 12 AB 1234")  # other spacing of a registered one: it is that vehicle
    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
    app.field("Amount ₹").fill("50")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    numbers = sorted(x["vehicle_no"] for x in app.get("expenses"))
    assert numbers == ["MH12AB1234", "MH21-3150"]
    # the Register button is still there, but optional
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Vehicle no.").fill("MH09ZZ9999")
    expect(app.page.get_by_role("button", name=re.compile(r"Register .*\(optional\)"))).to_be_visible()


def test_po_view_adds_missing_lines_and_new_expenses(app):
    ids = [app.add("expenses", date=d, category="Diesel", qty=1, amount=a, paid_to=p)["id"] for d, a, p in (
        ("2026-12-01", 100, "Raju"), ("2026-12-02", 200, "Anand"), ("2026-12-03", 300, "Kiran"))]
    po = app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": [ids[0]]}).json()
    app.go(f"po/{po['id']}")
    sheet = app.page.locator(".po-view")
    expect(sheet).to_contain_text("Total: ₹100")

    sheet.get_by_role("button", name="+ Add missing expense line").click()
    rows = app.page.locator("dialog tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text("Kiran")  # newest first
    expect(rows.nth(1)).to_contain_text("Anand")
    app.page.get_by_label("Search expenses").fill("anand")
    expect(rows).to_have_count(1)
    app.page.get_by_label("Add Diesel Anand 200").check()
    expect(app.page.locator("dialog")).to_contain_text("PO becomes ₹300")
    app.page.get_by_role("button", name="Add to PO").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    expect(sheet).to_contain_text("Total: ₹300")
    expect(sheet.locator("tr", has_text="Anand")).to_be_visible()

    sheet.get_by_role("button", name="+ New expense").click()
    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
    app.field("Amount ₹").fill("45")
    app.field("Paid to").fill("Gate")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    expect(sheet).to_contain_text("Total: ₹345")
    new = [x for x in app.get("expenses") if x["paid_to"] == "Gate"][0]
    assert new["po_id"] == po["id"]
    # the one left over is still offered
    sheet.get_by_role("button", name="+ Add missing expense line").click()
    expect(app.page.locator("dialog tbody tr")).to_have_count(1)
    expect(app.page.locator("dialog tbody tr")).to_contain_text("Kiran")


def test_department_master_screen_feeds_the_expense_dropdown_and_renames(app):
    app.go("departments")
    for name in ("ACCOUNTS DEPTT", "Garden"):
        app.page.get_by_role("button", name="+ Add department").click()
        app.field("Name").fill(name)
        app.page.get_by_role("button", name="Save").click()
        expect(app.page.locator("dialog")).to_have_count(0)
    garden = next(d for d in app.get("departments") if d["name"] == "Garden")
    app.page.request.put(f"{app.url}/api/departments/{garden['id']}", data={"name": "Garden", "active": False})
    app.go("expenses")
    with app.page.expect_response("**/api/departments"):
        app.page.get_by_role("button", name="+ Add expense").click()
    box = app.field("Department")
    expect(box.locator("option")).to_have_text(["—", "ACCOUNTS DEPTT"])  # a switched-off one is not offered
    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
    app.field("Amount ₹").fill("40")
    box.select_option("ACCOUNTS DEPTT")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    accounts = next(d for d in app.get("departments") if d["name"] == "ACCOUNTS DEPTT")
    app.page.request.put(f"{app.url}/api/departments/{accounts['id']}", data={"name": "ACCOUNTS", "active": True})
    app.go("money")
    app.go("expenses")
    expect(app.row("ACCOUNTS")).to_be_visible()
    assert [x["department"] for x in app.get("expenses")] == ["ACCOUNTS"]


def test_po_view_totals_by_department(app):
    for name in ("IT", "Food"):
        app.add("departments", name=name)
    ids = [app.add("expenses", date="2026-12-01", category=c, amount=a, department=d)["id"] for c, a, d in (
        ("Diesel", 1000, "IT"), ("Parking", 200, "IT"), ("Diesel", 500, "Food"), ("Parking", 30, ""))]
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": ids})
    po = next(e for e in app.get("money-entries") if e["kind"] == "PO")
    app.go(f"po/{po['id']}")
    rows = app.page.locator(".by-department tbody tr")
    expect(rows).to_have_count(3)
    expect(rows.nth(0)).to_contain_text("IT2₹1,200")
    expect(rows.nth(1)).to_contain_text("Food1₹500")
    expect(rows.nth(2)).to_contain_text("(not entered)1₹30")
    expect(app.page.locator(".by-department tfoot")).to_contain_text("Total4₹1,730")


def test_po_request_window_filters_and_select_all_takes_only_the_lines_shown(app):
    for day, cat, amount, no, who in (("2026-12-01", "Diesel", 100, "MH1", "Raju"), ("2026-12-05", "Diesel", 200, "MH2", "Raju"),
                                      ("2026-12-03", "Petrol", 50, "MH1", "Raju"), ("2026-12-09", "Parking", 30, "", "Sable")):
        app.add("expenses", date=day, category=cat, amount=amount, vehicle_no=no, paid_to=who)
    app.go("expenses")
    app.page.get_by_role("button", name=re.compile("^Create PO request")).click()
    dialog = app.page.locator("dialog.modal")
    rows = dialog.locator(".po-lines tbody tr")
    expect(rows).to_have_count(4)
    dialog.locator("thead").get_by_role("button", name=re.compile("^Header: sort and filter")).click()
    app.page.get_by_role("dialog", name=re.compile("^Header: sort and filter")).get_by_role("option", name="Diesel", exact=True).click()
    expect(rows).to_have_count(2)
    dialog.get_by_label("Select all (2)").check()
    expect(dialog).to_contain_text("2 of 4 selected · ₹300")
    dialog.get_by_role("button", name="Clear filters").click()
    expect(rows).to_have_count(4)
    expect(dialog).to_contain_text("2 of 4 selected · ₹300")  # ticks stay when the filter changes
    dialog.get_by_placeholder("Search…").fill("sable")
    expect(rows).to_have_count(1)
    expect(dialog).to_contain_text("(2 hidden by the filter)")
    dialog.get_by_role("button", name="Create PO request").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    po = next(e for e in app.get("money-entries") if e["kind"] == "PO")
    assert sorted(x["amount"] for x in app.get("expenses") if x["po_id"] == po["id"]) == [100, 200]


def test_po_view_numbers_lines_across_headers(app):
    ids = [app.add("expenses", date=day, category=cat, amount=amount, vehicle_no=no)["id"] for day, cat, amount, no in (
        ("2026-12-03", "Petrol", 50, "MH1"), ("2026-12-05", "Diesel", 200, "MH2"), ("2026-12-01", "Diesel", 100, "MH1"))]
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": ids})
    po = next(e for e in app.get("money-entries") if e["kind"] == "PO")
    app.go(f"po/{po['id']}")
    lines = app.page.locator("table.grouped tbody tr:has(td[data-label='Sr. No.'])")
    expect(lines).to_have_count(3)
    expect(app.page.locator("table.grouped thead th").first).to_have_text("Sr. No.")
    for i, (sr, text) in enumerate((("1", "01-12-2026"), ("2", "05-12-2026"), ("3", "03-12-2026"))):  # Diesel by date, then Petrol
        expect(lines.nth(i).locator("td").first).to_have_text(sr)
        expect(lines.nth(i)).to_contain_text(text)
    app.page.locator("thead").get_by_role("button", name=re.compile("^Vehicle: sort and filter")).first.click()
    app.page.get_by_role("dialog", name=re.compile("^Vehicle: sort and filter")).get_by_role("option", name="MH1", exact=True).click()
    expect(lines).to_have_count(2)
    expect(lines.nth(0).locator("td").first).to_have_text("1")
    expect(lines.nth(1).locator("td").first).to_have_text("2")  # numbers follow what is shown


def test_vehicle_department_fills_the_expense_and_shows_on_the_dashboard(app):
    for name in ("Stores", "Garden"):
        app.add("departments", name=name)
    app.go("vehicles")
    app.page.get_by_role("button", name="+ Add vehicle").click()
    app.field("Vehicle no.").fill("MH21AA3001")
    app.field("Allocated to department").select_option("Stores")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    expect(app.row("MH21AA3001").locator("td[data-label='Allocated to department']")).to_have_text("Stores")
    app.go("expenses")
    app.page.get_by_role("button", name="+ Add expense").click()
    app.field("Header").select_option("Parking")
    app.field("Vehicle no.").click()
    app.page.get_by_role("option", name=re.compile("^MH21AA3001")).first.click()
    expect(app.field("Department")).to_have_value("Stores")  # from the vehicle
    app.field("Department").select_option("Garden")  # what is chosen by hand stays
    app.field("Vehicle no.").click()
    app.page.get_by_role("option", name=re.compile("^MH21AA3001")).first.click()
    expect(app.field("Department")).to_have_value("Garden")
    app.go("summary")
    table = app.page.locator("table.by-department-vehicles")
    expect(table.locator("tbody tr").first).to_contain_text("Stores")
    expect(table.locator("tfoot")).to_contain_text("Total")


def test_vehicle_master_2w_takes_a_typed_name(app):
    app.add("drivers", name="Navin")
    app.go("vehicles")
    app.page.get_by_role("button", name="+ Add vehicle").click()
    app.field("Type").select_option("2W")
    expect(app.page.locator("dialog").get_by_text("Driver", exact=True)).to_have_count(0)
    app.field("Vehicle no.").fill("MH21AA5001")
    app.field("Name").fill("Ravi Patil")
    app.field("Contact no.").fill("9876543210")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog.modal")).to_have_count(0)
    expect(app.row("MH21AA5001").locator("td[data-label='Driver']")).to_have_text("Ravi Patil")
    app.page.get_by_role("button", name="+ Add vehicle").click()
    app.field("Type").select_option("4W")
    expect(app.page.locator("dialog").get_by_text("Name", exact=True)).to_have_count(0)
    expect(app.page.locator("dialog").get_by_text("Contact no.", exact=True)).to_have_count(0)
    expect(app.field("Driver")).to_be_visible()
