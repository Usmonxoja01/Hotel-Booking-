# ADR-006: Reads that may be a moment old go to a replica
**Status:** accepted (P12)

**Decision.** A PostgreSQL streaming replica (`replica` service, `HOTEL_REPLICA_DB`). Writes and the booking check always use the primary. `GET /reservations/{id}` and cache-miss searches may read the replica. After every write the response sets cookie `hotel-wrote-at`; for **5 seconds** that guest's reads go to the primary (`ReadYourWrites`).

**Which reads may be a moment old:** search results (already up to 30 s old by ADR-002), booking pages of guests who did *not* just write. **Which may not:** the booking rule (primary, ADR-003), the page of a guest who has just booked or cancelled.

**Costs.** The 5-second window is a guess that must exceed normal replica lag (`replica-lag.md`); a second server to run; if the replica stops, reads must fall back to the primary or the app must decide to wait (`replica-lag.md`, step 5). The cookie is per browser: a receptionist who books for Omar by phone and Omar's phone looking at the page are different clients.

**Rejected.** Making every booking wait for the replica (synchronous replication): the booking stops when the replica stops.
