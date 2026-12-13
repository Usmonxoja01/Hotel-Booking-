# Two databases, by hand (P12b)

## Both or neither — without promises (the bug)
Two `psql` terminals, one per database. `COMMIT` the booking in the hotel database, then (pretend the machine dies) the payment is never written: **a room is booked and nobody paid.** The other order leaves a payment for a room nobody has.

## With promises (`PREPARE TRANSACTION`)
Both databases run with `max_prepared_transactions = 20` (see `docker-compose.yml`).
```sql
-- hotel database
BEGIN; INSERT INTO reservations (id, guest_name, guest_email, room, check_in, check_out, status)
       VALUES ('R101','Maya','maya@example.com','R7','2026-11-12','2026-11-14','Confirmed');
PREPARE TRANSACTION 'h-R101';
-- payments database
BEGIN; INSERT INTO payments (reservation_id, amount_eur, status) VALUES ('R101', 240, 'Charged');
PREPARE TRANSACTION 'p-R101';
-- the decision is written down, then:
COMMIT PREPARED 'h-R101';   -- hotel
COMMIT PREPARED 'p-R101';   -- payments
```
Code: `hotel_booking/twophase.py`, tests `test_10…test_13` (`HOTEL_DEPOSIT_MODE=2pc` uses it from the API).

## Kill the coordinator between the phases (real output)
```text
-- terminal 1: booking, then PREPARE (the coordinator dies right here)
 gid:  h-R101        visible_reservations: 0      <- nobody can see the booking
-- Omar asks for R7 13-15 (waits for the stuck promise; we gave it 2 s):
ERROR:  canceling statement due to lock timeout
CONTEXT:  while checking exclusion constraint on tuple (0,1) in relation "reservations"
-- finishing it by hand:
COMMIT PREPARED 'h-R101'   ->   R101 | Confirmed
```
What this shows: **the stuck promise** — the booking is neither visible nor gone; **the guest who waits** — Omar's request is blocked on a lock; **the locks nobody holds** — no session owns them any more, so a restart of the app does not release them, and `pg_prepared_xacts` is the only place to see them. Finishing it: look at the coordinator's `decisions` table; `commit` → `COMMIT PREPARED` on both, no decision → `ROLLBACK PREPARED` on both. `TwoPhaseBooking.recover()` does exactly this (tests `test_12`, `test_13`).
