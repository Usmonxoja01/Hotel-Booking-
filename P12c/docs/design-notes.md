# Design notes

# P03 design notes
**Step 1 — why design first.** Drawing is cheaper than coding: a wrong box costs a minute, a wrong class costs a week. The diagram is where the team agrees *before* the code exists.
**Step 8 — what went wrong in the race.** Two requests both checked "is R7 free?" before either saved. Both got *Accepted*; the same room was sold twice. The check and the save are two steps (`interleaving.md`). `python main.py --race` is the in-process version of it.

# P04 design notes
**What refactoring is.** Changing structure without changing behaviour; the 8–9 behaviour tests are the proof.
**What our code breaks (SOLID).** Before: `BookingService` created `ReservationStore` and `EmailSender` itself → breaks *Dependency Inversion* (depends on concrete classes), *Open/Closed* (SMS means editing `Reserve`), *Single Responsibility* (rules + storage choice + email).
**After.** `BookingService(catalog, store, notifier)` depends on interfaces; `SmsSender` + `MultiSender` added without touching it (S5). Rule R6 added (`test_8`).
**Proof.** Same tests, same demo (nine lines), same race.

# P05 design notes
Four contexts, their words, rule owners and what crosses each border: `contexts.md`. Six measurable scenarios: `quality-scenarios.md`.

# P06 design notes
Four module folders; `Confirmation` carries plain strings so Notifications never depends on Reservations; Payments contract added; three border checks in `test_contracts.py`; broke it on purpose (red), undid it (green). Decision: ADR-001.

# P07 design notes
Estimate first (`capacity.md`), then PostgreSQL in Docker, the API contract (`openapi.yaml`), Flask web app on 5080, four API tests, PostgreSQL stores. The booking rule did not change — only the stores. Restart check passes.

# P08 design notes
Measured before changing anything: 2,000 queries per 1,000 searches. Cache-aside with a versioned key and 30 s TTL: 2 queries. The stale result is real and harmless for booking. ADR-002.

# P09 design notes
Reproduced the double booking on purpose (also with one app copy once the database rule is missing), wrote the interleaving, compared lock / `FOR UPDATE` / optimistic / exclusion constraint with numbers. Chose the constraint: **the rule that cannot be forgotten**. ADR-003.

# P10 design notes
Email moved off the booking request onto a bounded queue with a worker; a failure never loses a booking; a full queue drops and counts. Weakness found later: a dead app forgets the queue (ADR-004, superseded by ADR-008).

# P11 design notes
A lost reply used to make a retry say "room taken — by Maya". Idempotency key claimed in the booking's own transaction; same key + different body = 422; retry helper with full jitter and a deadline. ADR-005.

# P12 design notes
Replica for reads, cookie `hotel-wrote-at` sends the writer to the primary for 5 s. ADR-006. Lag numbers: `replica-lag.md` (to be measured on your machine).

# P12b design notes
Payments database with prepared transactions; coordinator with a written decision; recovery of a stuck promise; cost ≈ 2.5×. ADR-007.

# P12c design notes
Outbox + relay + broker + idempotent email service; booking as a saga with compensation, recovery at start and an in-tray; version vector with kept clashes. ADR-008.

