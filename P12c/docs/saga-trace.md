# The booking as a saga (P12c steps 3–4)
A deposit through a card company cannot be part of our transaction. One booking is **three commits on two systems**:

1. **Hold** — reservation `Pending` + `saga_runs` row `Held`, one transaction (the room is held by the exclusion constraint).
2. **Charge** — the card company charges, **once per reservation id** (calling again returns the same payment).
3. **Confirm** — reservation `Confirmed`, `saga_runs` `Done`, the confirmation note in the outbox, one transaction.

Every step has a way back (compensation): a declined charge releases the room; a charge whose hold ran out is refunded.

## Card declines (`HOTEL_CARD_DECLINE=omar@example.com`)
```text
Maya R7  -> 201 {"depositEur":240,"id":"R101","status":"Confirmed"}
Omar R8  -> 402 card declined for omar@example.com
search 13-15 Nov                 -> R8 is free again
saga_runs: R101 Done pay-R101 | R102 Declined          reservations: R101 Confirmed | R102 Cancelled
```
## Kill the app after the charge (`HOTEL_CRASH_AT=after-charge`), then recover
```text
POST maya-r7.json                -> connection dropped (the app exited)
reservations: R101 Pending       saga_runs: R101 Held        card company books: charged pay-R101, 240
--- restart: recovery at start
saga recovery: {'completed': ['R101'], 'compensated': [], 'needs_human': []}
reservations: R101 Confirmed     saga_runs: R101 Done        card company: still ONE charge
```
Room held, money taken, not yet confirmed — the saga log is what let us finish. Charging again was safe because the charge is idempotent per reservation id.

## Hold expired and the card company refuses the refund
(`HOTEL_HOLD_SECONDS=0 HOTEL_CARD_REFUSE_REFUNDS=1`, app killed after the charge)
```text
saga recovery: {'completed': [], 'compensated': [], 'needs_human': ['R101']}
GET /intray -> [{"kind":"refund-refused","reservation_id":"R101",
                 "detail":"card company refused to refund pay-R101; payment pay-R101 must be refunded by hand"}]
reservations: R101 Cancelled     saga_runs: R101 NeedsHuman
```
A charge that went through **cannot be rolled back, only refunded** — and a refund can be refused. The honest answer is a row in the **in-tray** for a person, not a retry loop. Tests: `test_6…test_10` in `test_saga_outbox.py` and `test_8` in `test_postgres.py`.
