# Cache experiment (P08)
Machine: sandbox container, PostgreSQL 16 and Redis on localhost, Flask development server, 1,000 sequential searches for 12–14 Nov (`python tools/measure.py`). Your numbers will differ; the **shape** will not.

| Row | Average | p95 | Searches | Cache hits | Database queries |
|-----|--------:|----:|---------:|-----------:|-----------------:|
| No cache | 13.71 ms | 18.94 ms | 1,000 | 0 | **2,000** |
| Cache-aside, TTL 30 s | 1.03 ms | 1.14 ms | 1,000 | 999 | **2** |

Result: 99.9 % fewer database queries, average time ÷ 13 (S1 and S6). The first search is the only miss; the 999 others never touch PostgreSQL.

## Stale result
Started with `HOTEL_INVALIDATE=0` (cache never told about changes):
1. `GET /rooms/available` → R7, R8
2. Maya books R7 → `201 R101`
3. `GET /rooms/available` again → **R7, R8 — R7 is still listed (stale)**
4. Omar asks for R7 → `409` — booking reads PostgreSQL, never the cache, so the **stale cache cannot cause a double booking**; it only makes the search tell a small lie for up to 30 s.

## Invalidation
A successful `POST` or `DELETE` raises `availability:version`. Keys contain the version (`availability:v{version}:{checkIn}:{checkOut}`), so every old key is simply never asked for again. Result with invalidation: after Maya's booking, the search shows **R8 only**; after her cancellation, R7 and R8 again. Tests: `test_7_without_invalidation…`, `test_8_every_change_invalidates_the_cache`.

## Hot key and the next bottleneck
If everyone searches 31 Dec–2 Jan, all searches use **one key**. That is fine for a read (one Redis `GET`) and a miss is rare (once per change or 30 s). But every booking now bumps the version, so a busy booking period makes the cache miss more often, and the work moves to `POST /reservations` and PostgreSQL's single writer: the next bottleneck is the **write path**, which is exactly where P09 puts the correctness rule.
