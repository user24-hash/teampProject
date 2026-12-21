# STH Logistics (temporary replacement for the Excel sheets)

React screens, FastAPI backend, SQLite database. No login: anyone on the office network can add, change and delete, so keep it inside the office network.

## Run

**First time on a computer:** install Python 3.12 (tick "Add to PATH") and Node.js LTS, then double-click `setup.bat`. It needs internet. Wait for "Setup finished".

**Every time after that:** double-click `start.bat` and keep its window open. Open `http://localhost:8050`, or `http://<this-computer's-ip>:8050` from another computer. If other computers cannot connect, allow Python through Windows Firewall for private networks.

Run `setup.bat` again after anything in the code is changed, including the message contacts. It does not touch your data.

## Dashboard

The first screen: money and where it went, work still open (each line opens the screen where it is done), today's driver attendance, and vehicles total against allocated for any day.

- **Given to teams** comes from the Action Plan (numbers of vehicles, not particular ones) for teams present that day.
- **On guest trips** counts the different cars entered on that day's arrivals and departures.
- **Free** = total − given to teams − on guest trips.
- **PO without detail** in the spending chart is old POs that have no expense lines.

## Demo Sessions

One line for each demo, with its vehicle and driver. The pickup time is filled in as 1 hour before the start and can be changed.

- A row is highlighted if it has no vehicle or driver, if the vehicle or driver is also on another demo or guest trip within 2 hours, or if the driver is marked absent or on leave. It can still be saved.
- **Message** (once a driver is chosen) writes the message for that one demo for WhatsApp, to the driver and to the group. A cancelled demo says CANCELLED in its first line. You press send yourself.
- The message starts with the event's name (Event type, e.g. DEMO), then TODAY or TOMORROW when it is one of those days, then the date as `Date - 13/12/2026`.
- **Message** also has a **Group message**: the same text, with a WhatsApp button for the Team lead person (the Team lead mobile typed on the demo). Every line of the message comes from a box of that demo (Event / Location, Sampark sutra, Lead by, Team lead person, Team lead mobile, Pickup place and time, the vehicle and the driver); an empty box leaves its line out. Nothing is fixed in the code or in settings.
- **Names and phones fill each other** on the demo, guest trip, expense, driver and action plan forms: a name typed before brings its latest phone, a full phone number brings its name. Only an empty box (or one the form filled itself) is filled; what you typed is never replaced.
- **Times** are typed as `hh:mm` with an AM / PM choice (typing `18:30` means 06:30 PM), and shown as `06:30 PM` in every list, on the Dashboard, in Vehicle Status and in the Excel reports. This is the same on every computer; the browser's own time box is not used because it follows each PC's Windows settings.
- Cars on demos are not counted as free on the Dashboard.

## Vehicle Register

The paper tracking sheet for vehicles given to staff: date, name, vehicle, from, to, approx km, vehicle type (2W/4W, with a filter), an optional driver for a 4W (that driver is then busy too), taken and return time, vehicle status. A line with no return time shows **Not returned**; edit it when the vehicle comes back. If it is not back 1.5 hours after the taken time, the app shows a pop-up, again every hour; this works only while the app is open in a browser and the taken time is filled. The vehicle must be on the Vehicle Master screen first. These lines are not part of the blank-format import or the Dashboard counts.

## Advances and POs

Every payment comes out of an advance. The app counts each new expense, salary or rent payment against the oldest advance that covers it; there is nothing to choose. A PO pays nothing: it is the record given to the Store for accounting. Saving is allowed when the money runs out, with a warning that the balance is below zero.

## PO printing and bill photos

- **Expenses** screen: **Bill date** is the day the bill was paid (optional; it is never filled in for you) and is shown on the PO. **Vehicle no.** can be any number: type it, or type to search the Vehicle Master and pick one (only the chosen **Type**, 2W or 4W, is listed). A number that is not in the Vehicle Master is saved as typed; **+ Register ... (optional)** in the list adds it to the Master if you want. A number typed with other spacing (`MH 12 AB 1234`) becomes the registered one. **Bills** on a line adds a photo of the shop bill (JPG or PNG, up to 5 a line; PDF files are not accepted).
- **Fuel and km** (bikes and cars the same): a vehicle's fuel is tracked once it is set up: **Tank size**, **Expected average (km/L)**, and a starting fuel and date. On its first trip in the **Vehicle Register** the form asks for this set-up itself (or **Don't track fuel**, for a hired or personal vehicle), and saves it to the Vehicle Master with the trip. Every trip of a tracked vehicle needs **Opening km** and **Opening fuel (L)** when it goes out (both filled in: the last closing km, and the fuel the app expects in the tank, i.e. the last closing fuel plus the bills since; both can be changed), and **Closing km** and **Closing fuel (L)** when it is back. Refuels on the trip are entered with **+ Expense** on the trip line (any header; after a fuel bill its **Bills** window opens); on the Expenses screen a fuel bill of a tracked vehicle asks its **Trip** (or *Not during a trip*, with a warning before saving). A fuel bill must have its litres. **Actual fuel used** on a trip = opening fuel + refuels - closing fuel; **expected** = km / expected average. Before a trip is marked returned the form shows both and the difference (red when more than 15% over), and asks to confirm. See the **Dashboard** section **Vehicle km and fuel** (search a vehicle for its day by day figures and its trips), the Vehicle Master tab **Fuel and km**, and the report **Vehicle km and fuel**. **Checks** lists: the last 30 days more than 15% over expected (from 100 km), an opening fuel more than 0.40 L away from the app's estimate (fuel gone while parked, or a missing bill), fuel bills not linked to a trip on a day with trips, km gaps, trips with no closing km, fuel left below zero, and tracked vehicles with no expected average.
- **Department Master** screen (Masters menu): the list of departments, each with **Active**. **Department** on **Expenses** (optional) and on the **Action plan** (required) is picked from it; a name not in the master is refused. Unticking **Active** hides a department from new entries but keeps it on old records. Renaming a department changes it on every expense and Action plan row. A department in use cannot be deleted. The Excel import adds any new department to the master (capitals and spaces do not matter: `accounts  deptt` takes the spelling `ACCOUNTS DEPTT` already there). On the first start with this screen, the master is filled with every department already used, Action plan first. Report **Spend by department**: one table with the total per department, and one with each department split by header.
- **Expenses** screen: there is a filter for every column, and **Print expenses** prints the lines the filters show.
- Both printouts are headed **Logistic PO Request**, carry no PO number, and list the expenses grouped by header, with a total for each header and a grand total. A filtered PO also prints its full total.
- **Money & Expenses** screen (tabs **Expenses**, **Advances**, **POs**, with the money figures on top; **Create PO request** is on the Expenses tab): **View** on a PO (it has the same filters) shows its expenses and for each header the count, quantity, amount, and the rate per L or kg (or the average). Under it, **By department** lists the lines and amount of each department (it prints too). **Print PO** prints that; **Print PO with bills** adds each bill photo on its own page. Choose "Save as PDF" in the print window to get a file.
- Photos are inside `sth.db`, so backups include them and grow with them. The Excel downloads do not include them. Deleting an expense deletes its photos for good.

## Salary, hired vehicles and expense headers

- **Attendance** screen has two tabs: **Month record** (every driver against every day; click a box and type **P** present, **H** half day, **L** leave, **A** absent, **Delete** to clear; arrow keys move between boxes; **Mark the rest Present** fills one chosen day) and **Salary** (what is left to pay each driver and the payment record). Salary is tracked **only for drivers of Kind "New"**; Regular drivers are paid by the company. First set **Salary**, **Per** and **Count salary from** on the Drivers Master screen. One day is the daily salary, or monthly ÷ 30. Present = 1, Half day = ½; Leave, Absent and unmarked days are not paid.
- **Vehicle Master** screen: **Hire and rent** to add a hired vehicle and its rent per day and to pay; **Month record** to mark **P** on each day it was present. Only P days are charged. One vehicle cannot have two hires on the same day.
- **Pay** adds the expense for you. Paying less carries the rest over; paying more is taken off next time. Marks of paid days are closed. To undo a payment, delete its expense (latest first).
- **Expense Header Master** screen: add, rename or switch off headers. Quantity is asked only where a unit (L or kg) is set.

## Driver attendance

On the **Attendance** screen the office marks each active driver Present, Half day, Leave or Absent. "Days worked" in the Driver attendance report counts a half day as 0.5. A driver with attendance cannot be deleted; untick **Active** instead.

## Excel export

- Every list: **Export to Excel** (follows the search and filters on screen).
- Reports: one report, or the full report with every sheet.
- **All data (backup)** on the Reports screen: every table in one file.

## Backup

The one file `backend/data/sth.db` is all the data. Each time the app starts, it copies that file to `backend/data/backups/`, one copy a day. An app left running for days makes no new copy, and the copies are on the same disk, so **also keep a copy on another computer**: stop the app and copy `sth.db`.

**To restore:** stop the app, keep a copy of the present `sth.db` somewhere else, put the backup file in `backend/data/`, rename it to `sth.db`, and start the app. Everything entered after that backup is lost, including its history.

The **All data (backup)** Excel download is for reading only. The app cannot restore from it.

## First-time import

While the app is empty, the Dashboard shows **Start here** with two buttons.

1. **Download blank format**, and fill it in. Its **How to fill** sheet explains every column. Or use the old workbook, `STH Program 2026-27.xlsx`, with its layout unchanged.
2. **Import from Excel**: choose the file and press **Check file**. Nothing is saved yet. Look at the row counts, dates and balance, and fix any error listed.
3. Press **Import**. Everything is saved, or nothing.

The box disappears once the app has data. Which advance paid an expense, attendance and history are not imported.

To **replace** existing data there is no button, only this command:

```bat
cd backend
.venv\Scripts\python import_excel.py "..\docs\supports\STH Program 2026-27.xlsx" --reset
```

`--reset` **deletes everything entered in the app** and imports the old workbook again, after saving a copy in `backend/data/backups/`. It does not read the blank format.

POs or advances added only in the old dashboard are not in the workbook: enter them on the Money & Expenses screen.

## Money rule

Balance in hand = advances − POs, as on the office sheet. Expenses not yet in a PO are shown as **Not billed yet** and are taken off the balance only when their PO is made. Use **Create PO request** on the Expenses screen for expenses already entered. A change that takes the balance below zero is saved, with a warning.

- Every expense can be edited or deleted, also one that is in a PO. The PO total then changes with it, and a PO with no expenses left is removed.
- A PO that has expenses cannot have its amount or type typed over. Change the expenses instead.
- Deleting a PO makes its expenses "not yet in a PO" again.

A vehicle or driver that is still used somewhere cannot be deleted.

## Long lists

Lists and **Create PO request** show 100 rows at a time, with **Show more** underneath. Totals, **Select all** and downloads still cover every matching row. Expenses and Money start with the newest date; guest lists start with the earliest. Click a heading to change the order.

Dates are shown and typed as DD-MM-YYYY. The **«** button hides the side menu on a computer screen.

## Advances

The **Expenses** screen has two buttons at the top: **Expenses** and **Advances**. Advances shows every advance from Store with what is used and what is left. An expense counts against its advance even before its PO is made, and old POs without expense lines are not counted, so the amounts left do not add up to the balance in hand.

## Vehicle Status and double booking

**Vehicle Status** shows every vehicle on a chosen day: free, planned (guest trip or demo) or with staff (Vehicle Register, not returned).

A vehicle or driver cannot be booked twice at the same date and time; a booking with no time takes the whole day. Two arrivals, or two departures, at the same time may share one car and driver. Cancelled and done bookings block nothing. A vehicle given out in the **Vehicle Register** cannot be booked from that date until its return time is filled. The register also refuses to give out a vehicle that someone else has, or that is booked that day.

**Create PO request** opens a list of every expense not yet in a PO, with **Select all**. The PO number is given automatically (PO-001, PO-002, …). In a PO's view each line has **Edit**, **Remove** (takes it out of the PO; the expense stays as Not billed) and **Delete** (deletes the expense). A PO with no lines left is removed. On a PO that has lines, **+ Add missing expense line** lists the expenses that are in no PO (newest first, with search) to tick and add, and **+ New expense** enters a new expense straight into the PO; the PO total follows. Adding lines raises the PO, so the balance in hand drops by the same amount.

## History

Each entry has a **History** button showing its own changes. The **History** screen lists every add, edit and delete: when, what changed from what to what, and from which computer (its network address; there is no login, so no person's name). A deleted entry keeps all its values there, so it can be typed in again. There is no undo button.

The app cannot edit or delete history. It is in the backup file and the "All data" download, and `--reset` import keeps it.

## Change things

| What | Where |
|---|---|
| Message heading and contact persons | `frontend/src/messageConfig.ts` |
| Name and vehicle number corrections used by the import | `backend/corrections.py` |
| Fields on a screen | `frontend/src/screens.ts` and `backend/models.py` (a new database field needs a fresh database) |
| Expense headers | `backend/models.py` and `frontend/src/screens.ts` |

## Tests

```bat
cd backend
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests
```

The browser tests (`tests/test_ui.py`) use Microsoft Edge and a temporary database, never your data. Build the screens first (`npm run build` in `frontend`, or run `setup.bat` once), otherwise they test the old build.
