# API check (P07 step 8)
The seven requests, run with `curl` against `http://localhost:5080` (PostgreSQL stores, empty database). Request bodies are in `docs/requests/`.

| # | Request | Answer |
|---|---------|--------|
| 1 | `GET /rooms/available?checkIn=2026-11-12&checkOut=2026-11-14` | `200` rooms R7, R8 |
| 2 | `POST /reservations` `maya-r7.json` | `201` `{"id":"R101","status":"Confirmed"}` |
| 3 | `POST /reservations` `omar-r7.json` (13–15 Nov) | `409` `room is not free for these nights` |
| 4 | `POST /reservations` `omar-r8.json` | `201` `{"id":"R102",…}` |
| 5 | `GET /reservations/R101` | `200` Maya, R7, 12–14 Nov, Confirmed |
| 6 | `DELETE /reservations/R101` | `204` |
| 7 | `DELETE /reservations/R101` again | `404` `reservation R101 not found or already cancelled` |

## Restart check
1. Book Maya's R7 (request 2). 2. Stop the app (Ctrl+C) and start it again. 3. `GET /reservations/R101` → still `200`, Confirmed. The reservation lives in PostgreSQL, not in the app's memory (S4).

```bash
curl -s -X POST http://localhost:5080/reservations -H "Content-Type: application/json" -d @docs/requests/maya-r7.json
curl -s http://localhost:5080/reservations/R101
```
(On Windows use `curl.exe`.)
