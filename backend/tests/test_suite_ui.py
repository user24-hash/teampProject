"""Screen cases from docs/test-suite.md that had no test. The ID in each name is the case in that file."""
import datetime as dt
import re
from urllib.parse import parse_qs, urlparse

import pytest
from test_import import WORKBOOK
from test_import_button import filled, good
from test_ui import app, browser, expect, pytestmark, server  # noqa: F401

TODAY = dt.date.today()


def day(offset):
    return (TODAY + dt.timedelta(days=offset)).isoformat()


def button(scope, name, **kw):
    return scope.get_by_role("button", name=name, **kw)


def advance(app, amount):
    return app.add("money-entries", date="2026-12-01", kind="Advance", amount=amount)


def cars(app):
    a = app.add("drivers", name="Driver A", phone="9000000001")
    car = app.add("vehicles", vehicle_no="MH01AA1111", model="Innova", driver_id=a["id"])
    return a, car


def save(app):
    button(app.page.locator("dialog"), "Save").click()


def test_NAV_01_menu_headings_for_attendance_and_history(app):
    app.go("summary")
    for link, heading in (("Attendance", "Driver attendance"), ("History", "History")):
        app.page.get_by_role("link", name=link, exact=True).click()
        expect(app.page.locator("main h1")).to_have_text(heading)


def test_MON_03_warning_only_when_crossing_zero(app):
    advance(app, 100)
    app.go("money/pos")
    for amount in ("300", "50"):
        button(app.page, "+ Add PO without lines").click()
        app.field("Date").fill(day(0))
        app.field("Amount ₹").fill(amount)
        save(app)
        expect(app.page.locator("dialog")).to_have_count(0)
        app.page.wait_for_load_state("networkidle")
    assert [m for m in app.dialogs if "below zero" in m] == [
        "Saved, but the balance in hand is now below zero (₹-200)."]


def test_IMP_10_11_a_changed_file_or_changed_app_stops_the_import(app, tmp_path):
    path = tmp_path / "fine.xlsx"
    path.write_bytes(filled(**good()))
    app.go("summary")
    button(app.page, "Import from Excel").click()
    dialog = app.page.locator("dialog")
    importing = button(dialog, "Import", exact=True)
    dialog.locator("input[type=file]").set_input_files(path)
    button(dialog, "Check file").click()
    expect(importing).to_be_enabled()
    other = tmp_path / "other.xlsx"
    other.write_bytes(filled(Drivers=[{"Name": "Z"}]))
    dialog.locator("input[type=file]").set_input_files(other)
    expect(importing).to_be_disabled()
    button(dialog, "Check file").click()
    expect(importing).to_be_enabled()
    app.add("drivers", name="Sneaky")
    importing.click()
    expect(dialog).to_contain_text("Not imported: the app already has data.")
    expect(importing).to_be_disabled()
    assert [d["name"] for d in app.get("drivers")] == ["Sneaky"]


@pytest.mark.skipif(not WORKBOOK.exists(), reason="real workbook not present")
def test_IMP_08_old_workbook_shows_what_to_check(app):
    app.go("summary")
    button(app.page, "Import from Excel").click()
    dialog = app.page.locator("dialog")
    dialog.locator("input[type=file]").set_input_files(WORKBOOK)
    button(dialog, "Check file").click()
    expect(dialog).to_contain_text("Please check these (")
    expect(dialog).to_contain_text("is not in Vehicle Master.")
    expect(button(dialog, "Import", exact=True)).to_be_enabled()


def message(app, guest):
    button(app.row(guest), "Message").click()
    return app.page.locator("dialog textarea")


def test_MSG_02_03_departure_wording_and_times(app):
    a, car = cars(app)
    app.add("trips", direction="Departure", guest_name="Ji", date="2026-12-26", time="06:05", mode="Flight",
            from_place="Chhatrapati Sambhajinagar Airport", to_place="Delhi", vehicle_id=car["id"], driver_id=a["id"])
    times = {"03:59": ("रात 3:59 बजे", "3:59 AM"), "04:00": ("सुबह 4:00 बजे", "4:00 AM"),
             "12:00": ("दोपहर 12:00 बजे", "12:00 PM"), "16:00": ("शाम 4:00 बजे", "4:00 PM"),
             "19:00": ("रात 7:00 बजे", "7:00 PM"), "00:30": ("रात 12:30 बजे", "12:30 AM")}
    for t in times:
        app.add("trips", direction="Departure", guest_name=f"T{t}", date="2026-12-26", time=t)
    app.go("departures")
    boxes = message(app, "Ji")
    button(app.page.locator("dialog"), "English").click()
    guest, driver = boxes.nth(0).input_value(), boxes.nth(1).input_value()
    for line in ("🙏 Pranaam Ji,", "Your drop from the Shivir for your onward journey has been arranged.",
                 "✈️ Flight to Delhi", "📍 Drop at: Chhatrapati Sambhajinagar Airport", "🚗 Car: MH01AA1111 (Innova)",
                 "👤 Driver: Driver A – 9000000001"):
        assert line in guest, line
    assert re.search(r"📅 Departure: Saturday,? 26 December 2026, 6:05 AM", guest) and "👥 Guests" not in guest
    assert "🚗 Guest drop – Saturday" in driver and "reach the stay early." in driver
    button(app.page.locator("dialog"), "हिंदी").click()
    hindi = boxes.nth(0).input_value()
    assert "सुबह 6:05 बजे" in hindi and "📍 ड्रॉप स्थान: Chhatrapati Sambhajinagar एयरपोर्ट" in hindi
    app.page.keyboard.press("Escape")
    for t, (hi, en) in times.items():
        boxes = message(app, f"T{t}")
        for language, expected in (("हिंदी", hi), ("English", en)):
            button(app.page.locator("dialog"), language).click()
            assert expected in boxes.nth(0).input_value(), (t, expected)
        app.page.keyboard.press("Escape")


def whatsapp_number(app, phone):
    app.add("trips", direction="Arrival", guest_name=f"P {phone}.", guest_phone=phone)
    app.go("arrivals")
    button(app.row(f"P {phone}."), "Message").click()
    return urlparse(app.page.get_by_role("link", name="Open in WhatsApp").first.get_attribute("href")).path


@pytest.mark.parametrize("phone, path", [
    ("9876543210", "/919876543210"), ("+91 98765 43210", "/919876543210"),
    ("98765 43210 / 91234 56789", "/919876543210"), ("12345", "/"), ("0091 98765 43210", "/919876543210"),
])
def test_MSG_04_whatsapp_numbers(app, phone, path):
    assert whatsapp_number(app, phone) == path


def test_MSG_04_whatsapp_number_with_leading_zero(app):
    assert whatsapp_number(app, "09876543210") == "/919876543210"


def test_REP_18_dates_go_into_the_excel_links(app):
    app.go("reports")
    button(app.page, "Expenses", exact=True).click()
    app.page.locator("main input[type=date]").first.fill("2026-12-02")
    link = lambda name: app.page.get_by_role("link", name=name).get_attribute("href")
    expect(app.page.get_by_role("link", name="⬇ Export this report to Excel")).to_have_attribute(
        "href", "/api/reports/expenses.xlsx?start=2026-12-02")
    assert link("⬇ Full report (all sheets)") == "/api/reports/full.xlsx?start=2026-12-02"
    assert link("⬇ All data (backup)") == "/api/export.xlsx"
    expect(app.page.locator("main")).to_contain_text("Nothing to show.")


def test_DASH_05_08_needs_another_driver_and_copy_summary(app):
    driver = app.add("drivers", name="A")
    app.add("trips", direction="Departure", guest_name="G", date=day(0), driver_id=driver["id"])
    app.page.request.post(f"{app.url}/api/attendance/mark",
                          data={"date": day(0), "driver_ids": [driver["id"]], "status": "Absent"})
    app.add("money-entries", date=day(0), kind="Advance", amount=1500)
    soon = dt.datetime.now() + dt.timedelta(hours=3)
    app.add("trips", direction="Arrival", guest_name="Soon Guest", date=soon.date().isoformat(),
            time=soon.strftime("%H:%M"), to_place="CSN Airport")
    app.page.add_init_script("window.__copied = ''; Object.defineProperty(navigator, 'clipboard', "
                             "{ value: { writeText: async (t) => { window.__copied = t } } })")
    app.go("summary")
    expect(app.page.locator("main")).to_contain_text("Needs another driver: A (absent): departure of G")
    button(app.page, "Copy summary").click()
    expect(app.page.get_by_text("Copied. Paste it in WhatsApp.")).to_be_visible()
    text = app.page.evaluate("window.__copied")
    for part in ("*STH Vehicle Management –", "💰 Advance: ₹1,500 | Spent: ₹0 | Balance: *₹1,500*",
                 "Drivers present: 0/1", "*Arrivals – next 48 hours:* 1", "Soon Guest – CSN Airport – *NO CAR YET*"):
        assert part in text, (part, text)


def test_TRIP_02_no_message_window_for_done_or_no_driver(app):
    cars(app)
    app.add("vehicles", vehicle_no="MH03CC3333", wheels="2W")
    app.go("arrivals")
    for guest, car, status in (("Done one", "MH01AA1111", "Done"), ("No driver", "MH03CC3333", "Pending")):
        button(app.page, "+ Add arrival").click()
        app.field("Guest name").fill(guest)
        app.choose("Car", car)
        app.field("Status").select_option(status)
        save(app)
        expect(app.row(guest)).to_have_count(1)
        expect(app.page.locator("dialog")).to_have_count(0)


def test_TRIP_04_05_07_order_no_car_and_filters(app):
    for name, date, time, mode, count in (("Late", "2026-12-22", "10:00", "Train", 3),
                                          ("Evening", "2026-12-20", "18:00", "Train", 1),
                                          ("Morning", "2026-12-20", "09:00", "Flight", 2),
                                          ("Awaited", None, None, "", 1)):
        app.add("trips", direction="Arrival", guest_name=name, date=date, time=time, mode=mode, guest_count=count)
    app.add("trips", direction="Departure", guest_name="Leaving", date="2026-12-20")
    app.go("arrivals")
    rows = app.page.locator("main tbody tr")
    expect(rows).to_have_text([re.compile(n) for n in ("Morning", "Evening", "Late", "Awaited")])
    expect(rows.first).to_contain_text("No car")
    expect(app.page.locator("main tfoot")).to_contain_text("7")
    app.page.locator("th button.sort", has_text="Arrival date").click()
    expect(rows).to_have_text([re.compile(n) for n in ("Late", "Evening", "Morning", "Awaited")])
    app.filter_by("Mode", "Flight")
    expect(rows).to_have_count(1)
    href = app.page.get_by_role("link", name="⬇ Export to Excel").get_attribute("href")
    assert parse_qs(urlparse(href).query)["mode"] == ["Flight"]


def test_TRIP_06_status_chip(app):
    app.add("trips", direction="Arrival", guest_name="Chip", status="Done")
    app.add("trips", direction="Arrival", guest_name="Gone", status="Cancelled")
    app.go("arrivals")
    button(app.row("Chip"), "Done").click()
    expect(button(app.row("Chip"), "Pending")).to_be_visible()
    assert app.dialogs[-1] == "Mark Chip as Pending?"
    expect(button(app.row("Gone"), "Cancelled")).to_be_disabled()


def test_ATT_02_mark_the_rest(app):
    import datetime as dt
    label = dt.date.today().strftime("%d-%m-%Y")
    for name in ("Anil", "Bala", "Chetan"):
        app.add("drivers", name=name)
    app.go("attendance")
    anil = app.page.get_by_role("button", name=re.compile(f"^Anil, {label}"))
    anil.click()
    anil.press("A")
    button(app.page, "Mark the rest Present (2)").click()
    expect(app.page.get_by_role("button", name=re.compile(f"^Bala, {label}"))).to_have_text("P")
    expect(app.page.get_by_role("button", name=re.compile(f"^Chetan, {label}"))).to_have_text("P")
    expect(anil).to_have_text("A")
    expect(button(app.page, "Mark the rest Present (0)")).to_be_disabled()
    assert app.dialogs[-1].startswith("Mark 2 driver(s) as Present on ")


def test_UI_05_keyboard_only(app):
    app.go("expenses")
    add = button(app.page, "+ Add expense")
    add.focus()
    app.page.keyboard.press("Enter")
    expect(app.field("Date")).to_be_focused()
    app.field("Date").fill(day(0))
    app.field("Quantity (L)").fill("1")  # a fuel bill (Diesel is the first header) needs its litres
    app.field("Amount ₹").focus()
    app.page.keyboard.type("25")
    app.page.keyboard.press("Enter")
    expect(app.page.locator("dialog")).to_have_count(0)
    heading = app.page.locator("main th button", has_text="Amount")
    heading.focus()
    app.page.keyboard.press("Enter")
    expect(heading).to_contain_text("▲")
    app.page.keyboard.press("Enter")
    expect(heading).to_contain_text("▼")


def test_BAD_06_typed_html_stays_text(app):
    name = "<img src=x onerror=alert(1)>"
    app.add("trips", direction="Arrival", guest_name=name)
    app.go("arrivals")
    expect(app.row(name)).to_have_count(1)
    button(app.row(name), "Message").click()
    assert name in app.page.locator("dialog textarea").first.input_value()
    app.page.keyboard.press("Escape")
    app.go("history")
    expect(app.page.locator("main tbody")).to_contain_text(name)
    assert app.dialogs == [] and app.page.locator("main img").count() == 0


def test_D7_report_keeps_typed_text(app):
    app.add("expenses", date="2026-12-01", category="Other", amount=1, remarks="2026-02-30")
    app.go("reports")
    button(app.page, "Expenses", exact=True).click()
    expect(app.page.locator("main")).to_contain_text("2026-02-30", timeout=2000)


def test_D10_delete_question_for_the_last_line_of_a_po(app):
    line = app.add("expenses", date="2026-12-01", category="Other", amount=50)
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": [line["id"]], "po_no": "PO-5"})
    app.answer = False
    app.go("expenses")
    button(app.row("Other"), "Delete").click()
    assert "only line in PO PO-5. That PO will be removed." in app.dialogs[-1], app.dialogs[-1]
    other = [app.add("expenses", date="2026-12-01", category="Parking", amount=n)["id"] for n in (10, 20)]
    app.page.request.post(f"{app.url}/api/money/make-po", data={"expense_ids": other, "po_no": "PO-6"})
    app.page.reload()
    app.page.wait_for_load_state("networkidle")
    button(app.row("Parking").first, "Delete").click()
    assert "That PO will be reduced by" in app.dialogs[-1], app.dialogs[-1]
