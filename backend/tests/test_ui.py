"""Browser tests for the screens. They use Microsoft Edge and a temporary database.

Needs requirements-dev.txt and a built frontend (npm run build); skipped otherwise.
"""
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

BACKEND = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (BACKEND.parent / "frontend" / "dist" / "index.html").exists(),
                                reason="frontend is not built")


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            instance = p.chromium.launch(channel="msedge")
        except Exception as error:  # no Edge on this computer
            pytest.skip(f"Edge is not available: {error}")
        yield instance
        instance.close()


@pytest.fixture
def server():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "STH_DB": str(Path(tempfile.mkdtemp()) / "ui.db")}
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)],
                               cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "/api/categories", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    yield url
    process.terminate()
    process.wait(timeout=10)


class App:
    def __init__(self, page, url):
        self.page, self.url = page, url
        self.dialogs, self.answer, self.typed = [], True, None
        self.errors = []
        page.on("dialog", self._dialog)
        page.on("pageerror", lambda e: self.errors.append(str(e)))

    def _dialog(self, dialog):
        self.dialogs.append(dialog.message)
        if not self.answer:
            dialog.dismiss()
        elif dialog.type == "prompt":
            dialog.accept(self.typed or "")
        else:
            dialog.accept()

    def add(self, resource, **data):
        if resource == "expenses" and data.get("category") in ("Diesel", "Petrol", "CNG"):
            data.setdefault("qty", 1)  # a fuel bill has its litres
        response = self.page.request.post(f"{self.url}/api/{resource}", data=data)
        assert response.ok, response.text()
        return response.json()

    def get(self, path):
        return self.page.request.get(f"{self.url}/api/{path}").json()

    def go(self, page_name):
        self.page.goto(f"{self.url}/#/{page_name}")
        self.page.wait_for_load_state("networkidle")

    def row(self, text):
        return self.page.locator("tbody tr:not(.advances tr):not(.pay tr)").filter(has_text=text)

    def column_menu(self, column):
        """Opens the sort and filter panel in a column heading."""
        self.page.locator("thead").get_by_role("button", name=re.compile("^" + re.escape(column) + ": sort and filter")).first.click()
        return self.page.get_by_role("dialog", name=re.compile("^" + re.escape(column) + ": sort and filter"))

    def filter_by(self, column, value):
        """Filters a table to one value, from its column heading."""
        self.column_menu(column).get_by_role("option", name=value, exact=True).click()

    def date_range(self, column, start="", end=""):
        """Types a From / To in a date column's heading; the panel is left open."""
        panel = self.column_menu(column)
        if start:
            panel.locator("label", has_text="From").locator("input[type=text]").fill(start)
        if end:
            panel.locator("label", has_text="To").locator("input[type=text]").fill(end)
        return panel

    def choose(self, label, text):
        """Picks a vehicle in the searchable list: type to search, then click the option."""
        self.field(label).click()
        self.page.get_by_role("option", name=re.compile("^" + re.escape(text))).first.click()

    def field(self, label):
        span = self.page.locator("span", has_text=re.compile("^" + re.escape(label) + r"( \*)?$"))
        return self.page.locator("dialog label").filter(has=span).locator("input, select").first


@pytest.fixture
def app(browser, server):
    context = browser.new_context(viewport={"width": 1366, "height": 800})
    application = App(context.new_page(), server)
    yield application
    assert application.errors == []
    context.close()


def trip(app, name="Guest One", **extra):
    return app.add("trips", direction="Arrival", guest_name=name, date="2026-12-20", **extra)


def two_cars(app):
    a = app.add("drivers", name="Driver A")
    b = app.add("drivers", name="Driver B")
    app.add("vehicles", vehicle_no="MH01AA1111", driver_id=a["id"])
    app.add("vehicles", vehicle_no="MH02BB2222", driver_id=b["id"])
    return a, b


def expense(app, amount, paid_to):
    return app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=amount, paid_to=paid_to)


def test_status_click_asks_and_keeps_others_changes(app):
    row = trip(app)
    app.go("arrivals")
    app.page.request.put(f"{app.url}/api/trips/{row['id']}",
                         data={"direction": "Arrival", "guest_name": "Guest One", "remarks": "second user"})
    app.answer = False
    app.row("Guest One").locator(".chip").click()
    assert "Mark Guest One as Done?" in app.dialogs[-1]
    assert app.get("trips")[0]["status"] == "Pending"
    app.answer = True
    app.row("Guest One").locator(".chip").click()
    expect(app.row("Guest One").locator(".chip")).to_have_text("Done")
    assert app.get("trips")[0]["remarks"] == "second user"


def test_edit_form_refuses_to_overwrite_a_newer_change(app):
    row = trip(app)
    app.go("arrivals")
    app.row("Guest One").get_by_role("button", name="Edit").click()
    app.page.request.put(f"{app.url}/api/trips/{row['id']}",
                         data={"direction": "Arrival", "guest_name": "Guest One", "remarks": "newer"})
    app.field("Remarks").fill("older")
    app.page.get_by_role("button", name="Save").click()
    expect(app.page.locator("dialog .error")).to_contain_text("Someone else changed this")
    assert app.get("trips")[0]["remarks"] == "newer"


def test_driver_follows_the_car(app):
    a, b = two_cars(app)
    app.go("arrivals")
    app.page.get_by_role("button", name="+ Add arrival").click()
    car, driver = app.field("Car"), app.field("Driver")
    app.choose("Car", "MH01AA1111")
    expect(driver).to_have_value(str(a["id"]))
    app.choose("Car", "MH02BB2222")
    expect(driver).to_have_value(str(b["id"]))
    driver.select_option(str(a["id"]))  # chosen on purpose: kept, with a warning
    app.choose("Car", "— none —")
    app.choose("Car", "MH02BB2222")
    expect(driver).to_have_value(str(a["id"]))
    expect(app.page.get_by_text("usual driver is Driver B")).to_be_visible()


def test_used_vehicle_is_not_deleted(app):
    app.add("vehicles", vehicle_no="MH01AA1111")
    app.add("expenses", date="2026-12-01", category="Diesel", qty=1, amount=5, vehicle_no="MH01AA1111")
    app.go("vehicles")
    app.row("MH01AA1111").get_by_role("button", name="Delete").click()
    app.page.wait_for_timeout(500)
    assert "used in 1 expense line" in app.dialogs[-1]
    assert len(app.get("vehicles")) == 1


def test_late_search_reply_is_ignored(app):
    expense(app, 1, "Raju")
    expense(app, 2, "Anand")
    held = []
    app.go("expenses")
    app.page.route(re.compile(r"/api/expenses\?q=a$"), lambda route: held.append(route))
    box = app.page.get_by_placeholder("Search…")
    with app.page.expect_request(re.compile(r"/api/expenses\?q=a$")):
        box.fill("a")
    box.fill("anand")
    expect(app.page.locator("tbody tr:not(.advances tr)")).to_have_count(1)
    held[0].continue_()  # the older, wider reply arrives last
    app.page.wait_for_timeout(500)
    expect(app.page.locator("tbody tr:not(.advances tr)")).to_have_count(1)


def test_ticked_expenses_survive_a_search(app):
    expense(app, 100, "Raju")
    expense(app, 200, "Anand")
    app.go("expenses")
    app.page.get_by_label("Select all rows").check()
    app.page.get_by_placeholder("Search…").fill("raju")
    expect(app.page.locator("tbody tr:not(.advances tr)")).to_have_count(1)
    expect(app.page.get_by_role("button", name=re.compile("Create PO request"))).to_have_text("Create PO request (2 lines, ₹300)")
    expect(app.page.get_by_text("1 ticked line(s) hidden")).to_be_visible()


def test_form_keeps_focus_and_asks_before_discarding(app):
    app.go("arrivals")
    add = app.page.get_by_role("button", name="+ Add arrival")
    add.click()
    inside = "() => !!document.activeElement.closest('dialog')"
    assert app.page.evaluate(inside)
    for _ in range(30):
        app.page.keyboard.press("Tab")
        # Focus may leave for the browser's own bar (body), never for the page behind.
        assert app.page.evaluate("() => !document.activeElement.closest('.layout main, nav')"
                                 " || !!document.activeElement.closest('dialog')")
    app.field("Guest name").fill("Half typed")
    app.answer = False
    app.page.keyboard.press("Escape")
    app.page.keyboard.press("Escape")
    assert app.dialogs[-1] == "Discard what you typed?"
    expect(app.page.locator("dialog")).to_be_visible()
    app.answer = True
    app.page.get_by_role("button", name="Cancel").click()
    expect(app.page.locator("dialog")).to_have_count(0)
    expect(add).to_be_focused()
    # An untouched form closes without a question.
    count = len(app.dialogs)
    add.click()
    app.page.keyboard.press("Escape")
    expect(app.page.locator("dialog")).to_have_count(0)
    assert len(app.dialogs) == count


def long_data(app):
    two_cars(app)
    app.add("money-entries", date="2026-11-30", kind="Advance", amount=255000)
    for category in ["Diesel", "Petrol", "CNG", "Repair & Maint", "Gen & Maint", "Puncture", "Car Washing",
                     "Parking", "Travelling Tkt", "Driver Salary", "Other"]:
        app.add("expenses", date="2026-12-01", category=category, amount=140000, vehicle_no="MH01AA1111",
                paid_to="Dnyaneshwar Naikwade", phone="9999999999", remarks="CS PAID - 02/12/26")
    trip(app, "Abhishek Menwada, Sunil Bina, Abhishek Vidhisha, Rajeev Eran",
         from_place="Jalgaon Rly Station", to_place="Chhatrapati Sambhajinagar")


def test_every_report_fits_a_printed_page(app):
    long_data(app)
    app.go("reports")
    tabs = app.page.locator(".tabs button")
    for i in range(tabs.count()):
        app.page.emulate_media(media="screen")
        app.page.set_viewport_size({"width": 1366, "height": 800})
        tabs.nth(i).click()
        app.page.wait_for_load_state("networkidle")
        # A4 landscape less 8 mm margins is about 1060 px.
        app.page.set_viewport_size({"width": 1060, "height": 750})
        app.page.emulate_media(media="print")
        widest = app.page.evaluate(
            "() => Math.max(...[...document.querySelectorAll('table')].map(t => t.getBoundingClientRect().right))")
        assert widest <= 1061, f"{tabs.nth(i).text_content()} is cut off: {widest}px"


@pytest.mark.parametrize("page_name", ["summary", "arrivals", "departures", "expenses", "money", "vehicles",
                                       "drivers", "attendance", "plan", "departments", "reports", "history"])
def test_phone_screen_has_nothing_sideways(app, page_name):
    long_data(app)
    app.page.set_viewport_size({"width": 390, "height": 780})
    app.go(page_name)
    outside = app.page.evaluate("""() => [...document.querySelectorAll('main *')]
        .filter(e => !e.closest('.month-grid') && e.getBoundingClientRect().right > 391 && e.getBoundingClientRect().width)
        .map(e => e.tagName + ' ' + e.className).slice(0, 5)""")
    assert outside == []
    small = app.page.evaluate("""() => [...document.querySelectorAll('button, a.button, nav a')]
        .filter(e => { const r = e.getBoundingClientRect(); return r.width && r.height < 32 })
        .map(e => e.textContent).slice(0, 5)""")
    assert small == []


def test_dates_amounts_headings_and_labels(app):
    long_data(app)
    app.go("expenses")
    expect(app.page.locator("tbody tr:not(.advances tr)").first).to_contain_text("01-12-2026")
    expect(app.page.locator("tbody tr:not(.advances tr)").first).to_contain_text("1,40,000")
    expect(app.page.get_by_label("Search Expenses")).to_be_visible()
    app.date_range("Date", start="2026-12-01")
    expect(app.page.locator(".datebox input[type=text]").first).to_have_value("01-12-2026")
    app.go("reports")
    expect(app.page.locator("tbody")).to_contain_text("01-12-2026")
    expect(app.page.locator("tbody")).not_to_contain_text("2026-12-01")
    app.go("money")
    expect(app.page.locator("h1")).to_have_text("Money & Expenses")


def test_summary_shows_a_short_list_first(app):
    for i in range(8):
        trip(app, f"Guest {i}")
    app.go("summary")
    items = app.page.locator("ul.attention li")
    expect(items).to_have_count(5)
    app.page.get_by_role("button", name="Show all 8").click()
    expect(items).to_have_count(8)


@pytest.mark.parametrize("page_name", ["arrivals", "departures", "vehicles", "drivers", "money"])
def test_desktop_lists_fit_and_dates_stay_on_one_line(app, page_name):
    long_data(app)
    trip(app, "Prathana Ji, Chaitanya Ji, Vivekanand Ji, Tarun Dutta", mode="Flight", time="04:02",
         from_place="Prayagraj", to_place="Jalgaon Rly Station", remarks="Car in sheet: MH21BF6667")
    app.page.request.post(f"{app.url}/api/trips", data={"direction": "Departure", "guest_name": "G", "date": "2026-12-20"})
    app.go(page_name)
    overflow = app.page.evaluate(
        "() => Math.max(0, ...[...document.querySelectorAll('.table-wrap')].map(w => w.scrollWidth - w.clientWidth))")
    assert overflow <= 1, f"{page_name} is {overflow}px too wide"
    tall = app.page.evaluate("""() => [...document.querySelectorAll('td.date')]
        .filter(td => { const r = document.createRange(); r.selectNodeContents(td); return r.getClientRects().length > 1 })
        .length""")
    assert tall == 0


@pytest.mark.parametrize("width", [320, 768, 1024])
def test_no_sideways_scrolling_at_other_widths(app, width):
    car = app.add("vehicles", vehicle_no="MH21BQ5859", model="Innova Crysta")
    driver = app.add("drivers", name="RATNAKAR LANDGE", phone="9765104777")
    trip(app, "Prathana Ji, Chaitanya Ji, Vivekanand Ji", vehicle_id=car["id"], driver_id=driver["id"],
         from_place="Chhatrapati Sambhajinagar airport", to_place="Pratap Nagar residence", remarks="Two large bags")
    app.add("expenses", date="2026-12-01", category="Repair & Maint", amount=125000, qty=30.16, vehicle_no="MH21BQ5859",
            paid_to="NAVNATH NANNAVRE", phone="9049109944", remarks="AUTO FARE - BADNAPUR; CS PAID - 02/12/26")
    app.page.set_viewport_size({"width": width, "height": 800})
    for page_name in ("summary", "arrivals", "expenses", "vehicles", "drivers", "attendance", "plan"):
        app.go(page_name)
        over = app.page.evaluate("() => [document.documentElement.scrollWidth - innerWidth, "
                                 "...[...document.querySelectorAll('.table-wrap')].map(e => e.scrollWidth - e.clientWidth)]")
        assert max(over) <= 1, (page_name, over)


def test_menu_is_one_row_on_a_phone_and_files_are_compressed(app):
    app.page.set_viewport_size({"width": 390, "height": 800})
    app.go("history")
    assert app.page.locator("nav").bounding_box()["height"] < 60
    expect(app.page.locator("nav a.on")).to_be_in_viewport()
    html = app.page.request.get(app.url + "/").text()
    asset = "/assets/" + html.split('src="/assets/')[1].split('"')[0]
    reply = app.page.request.get(app.url + asset, headers={"Accept-Encoding": "gzip"})
    assert reply.headers.get("content-encoding") == "gzip"
