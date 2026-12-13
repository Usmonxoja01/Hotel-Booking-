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
