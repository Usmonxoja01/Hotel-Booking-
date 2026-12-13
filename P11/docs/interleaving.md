# Two guests, one room (P09)

## 1. The interleaving (what really happens)
`BookingService` **checks** for a clash and then **saves**. Time order of the two requests (check-in/out 12–14 and 13–15 Nov, room R7):

| t | Maya's request | Omar's request |
|---|----------------|----------------|
| 1 | `booked_rooms(12,14)` → `{}` (R7 free) | |
| 2 | | `booked_rooms(13,15)` → `{}` (R7 **still** free) |
| 3 | `INSERT R101 …` ✔ | |
| 4 | | `INSERT R102 …` ✔ (nothing stops it) |

Both checked before either saved. The check and the save are two steps; the gap between them is the bug. `HOTEL_SLOW_STEP=0.3` makes the gap 0.3 s so the race happens every time.

## 2. Result without the database rule (`no_double_booking` dropped)
```text
python tools/race_http.py http://localhost:5080 http://localhost:5081   (two app copies)
('Maya', 201, 'R102')
('Omar', 201, 'R101')
Double booking!          -> two rows for R7 on 13 Nov
python tools/race_http.py http://localhost:5080                         (one app copy)
('Maya', 201, 'R101')
('Omar', 201, 'R102')
Double booking!
```
## 3. A lock inside the app
The in-memory list store checks and saves **under one lock** (`InMemoryReservationStore.save`). `python main.py --race` prints `OK: 1 accepted, 1 refused`. This protects one process only.

## 4. A second instance
Two app copies share nothing in memory, so each has its own lock — and each has its own list. With two copies against one database the lock protects nothing: the result above (*Double booking!*) is what you get. The rule must live **where the data lives**.

## 5. `SELECT … FOR UPDATE` on a guard row (`tools/lock_experiment.py`)
All bookings of a room first lock one guard row. Measured:
```text
FOR UPDATE   : first waited 9 ms, second waited 457 ms (blocked until the first committed)
```
Correct, but every booking of a room is serialised, and a forgotten `FOR UPDATE` in one code path silently breaks it.

## 6. Optimistic version
Same guard row, no lock; each writer does `UPDATE … WHERE version = <what I read>` and retries when 0 rows change:
```text
optimistic   : retries {'first': 0, 'second': 1}, both finished after 1066 ms (nobody blocked, one redid the work)
```
Nobody blocks, but losers redo their work and **every code path must remember the version check**.

## 7. The exclusion constraint (chosen)
```sql
CONSTRAINT no_double_booking EXCLUDE USING gist (
    room WITH =, daterange(check_in, check_out, '[)') WITH &&) WHERE (status <> 'Cancelled')
```
The database refuses an overlapping row **whoever sends it**. The app maps the refusal to `OverlapRejected` → `Unavailable` → HTTP 409.
```text
two app copies, slow step 0.3 s:   ('Maya', 201, 'R101')  ('Omar', 409, None)   OK
one app copy:                       one 201, one 409                            OK
raw SQL in psql (no app at all):    ERROR: conflicting key value violates exclusion constraint   (test_2_…)
```
