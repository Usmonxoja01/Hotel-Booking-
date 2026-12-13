# ADR-005: Idempotent booking with an `Idempotency-Key`
**Status:** accepted (P11)

**Context.** When Maya presses *Book* again because the first answer never arrived, P09's rule answers `409` for her own room.

**Decision.** `POST /reservations` accepts an `Idempotency-Key` header. Table `idempotency_keys(key PRIMARY KEY, request_hash, reservation_id)`. The key is claimed **in the same transaction** as the booking; a second request with the same key waits, then collides on the primary key, and gets the **first answer** (`201`, same id, header `Idempotent-Replayed: true`). A stored `request_hash` that differs → `422`. Without a key, behaviour is unchanged. A client helper `retry()` retries with exponential backoff, **full jitter** and a **deadline** (`hotel_booking/retry.py`).

**Consequences.** A lost reply no longer loses the booking; two requests with the same key at once make one booking (`test_14…`, PostgreSQL `test_4…`). **Does not cover:** a client that generates a new key per attempt, keys never expiring (a cleanup job is future work), or protecting against two *different* guests wanting the same room (that is ADR-003).
