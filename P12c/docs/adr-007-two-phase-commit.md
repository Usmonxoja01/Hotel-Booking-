# ADR-007: Two-phase commit only between two databases we own
**Status:** accepted (P12b); scope narrowed by ADR-008

**Decision.** A booking and its deposit are committed together on the hotel database and the payments database with PostgreSQL two-phase commit, driven by `TwoPhaseBooking`: prepare both, write the decision in `decisions`, commit both; `recover()` finishes prepared transactions at start.

**Costs.** ~2.5× the time per booking (`two-phase-cost.md`); a crash between the phases leaves locks held by no session and blocks other guests until recovery (`two-databases.md`); needs `max_prepared_transactions`, which most managed databases switch off.

**What it will not do.** It cannot include a system we do not own. **A card company will never hold a transaction open for the hotel**, so the deposit through a card company uses a saga (ADR-008).
