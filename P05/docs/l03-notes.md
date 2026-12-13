# L03 notes
Four business areas of the hotel: **Rooms, Reservations, Payments, Notifications**. Chosen design: a **modular monolith** (ADR-001) rather than separate services — one team, one database, 40 rooms. First answer: the rule "one room, one night, at most one guest" belongs to Reservations.
