# Requirements

The hotel takes bookings on its website and at the reception desk. Both go into **one shared list**.
The rule that follows us through the whole course: **one room, one night, at most one guest.**

| Id | Requirement | Proof line (how we show it) |
|----|-------------|-----------------------------|
| R1 | A guest or receptionist can **search free rooms** for a range of nights. | `python main.py --demo` line 1: `R7, R8`; test `test_1_search_lists_free_rooms` |
| R2 | A guest or receptionist can **book** a free room and gets a booking id (`R101`…). | demo line 2; `test_2_book_is_accepted_with_id` |
| R3 | A booking that clashes with an existing one is **refused** (`Unavailable`, HTTP 409). The check-out day is free for the next guest. | demo line 3; `test_3_clash_is_refused`, `test_4_check_out_day_is_free_for_next_guest` |
| R4 | A booking can be **cancelled**; its nights are free again. | demo lines 6–7; `test_5_cancel_frees_the_nights` |
| R5 | A booking can be **viewed** by id: guest, room, nights, status. | demo line 5; `test_6_view_shows_the_booking` |
| R6 | (P04) **A failed confirmation email never loses a booking.** | `test_8_failed_email_never_loses_a_booking` |

## Added later (each has its own ADR or doc)

| Id | Requirement | Where |
|----|-------------|-------|
| R7 | Two guests booking the same room at the same moment: **at most one wins**, however many app copies run. | P09, `adr-003`, `test_3_race_between_two_app_copies_one_wins` |
| R8 | A booking request can be **retried safely** (`Idempotency-Key`). | P11, `adr-005` |
| R9 | A guest sees her own booking right after she made it, even when reads come from a replica. | P12, `adr-006` |
| R10 | A booking comes with a **deposit of 120 EUR a night**; booking and deposit happen **together or not at all**. | P12b/P12c, `adr-007`, `adr-008` |
| R11 | The confirmation email is **never lost** when the app dies after the booking. | P12c, `adr-008`, `outbox-trace.md` |

## Out of scope for version 1
Rates and taxes, accounts and logins, refunds when a guest cancels, room photos. A cancelled booking does **not** refund its deposit yet.
