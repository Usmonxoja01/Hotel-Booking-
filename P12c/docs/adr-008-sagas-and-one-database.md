# ADR-008: Sagas across companies, one database for everything else
**Status:** accepted (P12c)

**Decision**
| Job | Mechanism | Why |
|-----|-----------|-----|
| Booking rule (no double booking) | **Inside one database** (exclusion constraint) | One transaction is enough; no coordination needed. |
| Idempotency key + booking | **Inside one database** | Same transaction. |
| Booking + its confirmation note | **Inside one database** (outbox row in the booking's transaction) | The note cannot be lost or invented. |
| Booking + deposit through the **card company** | **Saga**: hold → charge → confirm, with compensation | Another company's system cannot join our transaction. |
| Booking + deposit in **two databases we own** | Two-phase commit (ADR-007), optional (`HOTEL_DEPOSIT_MODE=2pc`) | We control both ends. |
| Confirmation email | **Outbox → relay → broker → email service**, at-least-once, deduplicated by `message_id` | A dead app must not lose the email. |
| Front-desk text edits | **Version vector**, clashes kept for a person | Offline machines cannot agree in real time. |

**Rule of thumb:** keep a job inside **one database** whenever it can be; use a saga only where a system we do not own is involved.

**Costs.** Between the steps of a saga the world is visibly half-done (`Pending`); every step needs a compensation and a log (`saga_runs`); compensation can fail and then a human is needed (`intray`); everything must be idempotent. At-least-once delivery means every consumer must tolerate duplicates.

**Not covered.** Refund on guest cancellation; expiring `Pending` holds while the app is running (recovery runs at start only); the email service runs inside the app process in this project (it reads the broker like a separate service would).
