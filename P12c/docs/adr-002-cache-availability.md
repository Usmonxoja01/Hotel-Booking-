# ADR-002: Cache the availability search in Redis
**Status:** accepted (P08)

**Decision.** PostgreSQL is the **source of truth**. The search uses cache-aside: Redis first, PostgreSQL on a miss. Key `availability:v{version}:{checkIn}:{checkOut}`, **TTL 30 s plus invalidation**: every successful booking or cancellation raises `availability:version`. **Booking never reads the cache.** If Redis is down the search falls back to PostgreSQL.

**Why.** The search is the busiest, read-mostly part (`capacity.md`); measured 2,000 → 2 queries per 1,000 searches (`cache-experiment.md`).

**Consequences.** A search can be up to 30 s old when invalidation is missed (another app copy bumped nothing, Redis was down at that moment); that is acceptable because the booking itself is checked against the database. Cost: one more service to run.
