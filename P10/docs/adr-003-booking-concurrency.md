# ADR-003: The booking rule is enforced by a PostgreSQL exclusion constraint
**Status:** accepted (P09)

**Context.** Check-then-save lets two requests both pass the check (`interleaving.md`). It happens with one app copy and with several.

**Decision.** `EXCLUDE USING gist (room WITH =, daterange(check_in, check_out, '[)') WITH &&) WHERE (status <> 'Cancelled')` in `db/init.sql` (needs `btree_gist`). The store catches `ExclusionViolation` and raises `OverlapRejected`; the service returns `Unavailable` (HTTP 409). The check in `BookingService` stays as a friendly early answer; the **database has the last word**.

**Rejected repairs and their cost**
| Repair | Why not |
|--------|---------|
| Lock inside the app | Protects one process only; with two copies the double booking comes back. |
| `SELECT … FOR UPDATE` on a guard row | Correct but serialises all bookings of a room (second writer waited 457 ms in our experiment) and must be remembered in every code path. |
| Optimistic version column | No waiting, but losers retry (1 retry measured) and every code path must remember the version check. |

**Consequences.** No code path can bypass the rule, including raw SQL and future services. Cancelled and expired bookings (status `Cancelled`) release the nights. A `Pending` booking (saga hold) also holds the nights. Cost: a PostgreSQL-specific feature; an in-memory store needs its own lock to give the same answer in tests.
