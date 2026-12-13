# Replica lag (P12)

> **Honest note.** The code and the tests for read-your-writes are verified (`test_15…`, `test_16…`). The replica itself needs Docker, which was not available where this project was built, so the **lag numbers below are for you to measure** on your laptop. Fill in the table.

## Start
```bash
docker compose up -d --wait          # db, cache, replica, payments-db, broker
docker compose exec replica psql -U postgres -d hotel -c "select pg_is_in_recovery()"     # t
```
## Measure how far behind
Quiet (no writes):
```bash
docker compose exec db psql -U postgres -d hotel -c "select application_name, state, write_lag, flush_lag, replay_lag from pg_stat_replication"
```
Under a burst of writes (about 500 inserts in a loop), run the same query repeatedly. **Which number lies:** `pg_stat_replication.replay_lag` is `NULL` when the replica is idle, and `now() - pg_last_xact_replay_timestamp()` on the replica grows while there are *no* writes (it measures "time since the last write", not lag). Use bytes behind: `pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn)`.

| Situation | write_lag | replay_lag | bytes behind |
|-----------|-----------|------------|--------------|
| Quiet | _fill in_ | _fill in_ | _fill in_ |
| Burst of 500 writes | _fill in_ | _fill in_ | _fill in_ |

## Reproduce the empty refresh
`docker compose pause replica`, book Maya's R7, then `GET /reservations/R101` **without** the cookie → `404` (replica has not got it). With her cookie (`curl -c/-b`) → `200` from the primary. Unpause: the replica catches up and the page appears for everyone.

## When a machine stops
`docker compose stop replica`: reads without the cookie now fail or fall back. Our app has no automatic fallback yet: decide (and write down) whether `GET /reservations/{id}` should fall back to the primary (recommended) — and what happens to the primary if every read lands on it.
