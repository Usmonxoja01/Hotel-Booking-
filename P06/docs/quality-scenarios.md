# Quality scenarios (P05)

## Stakeholders
| Who | What they care about |
|-----|----------------------|
| Guests (Maya, Omar) | An honest answer: do I have the room? Fast search. |
| Receptionist | The same answer as the website, even on the phone. |
| Hotel owner | No double bookings, deposits that are really taken, low running cost. |
| Developers (us) | Changing one business rule without touching the others. |
| Operations | The app can be killed and restarted without losing anything. |
| Card company | Is another company's system; it will not take part in our transactions. |

## Six measurable scenarios
| # | Quality | Scenario (source → stimulus → response) | Measure | Where we check it |
|---|---------|------------------------------------------|---------|-------------------|
| S1 | Performance | 200 guests search within one minute at the peak | p95 ≤ 1 s | `tools/measure.py`: p95 **1.14 ms** with cache, 18.94 ms without (`cache-experiment.md`) |
| S2 | Integrity | Two requests book the same room for overlapping nights at the same moment | 0 double bookings, always; the loser gets 409 | `tools/race_http.py`, `interleaving.md`, test `test_3_race…` |
| S3 | Reliability | The app is killed right after a booking | the confirmation email is still sent after restart (≤ 1 minute) | `outbox-trace.md` |
| S4 | Durability | The app is stopped and started | 0 bookings lost | `api-check.md` (restart check), PostgreSQL |
| S5 | Modifiability | The hotel wants SMS as well as email | 0 existing files change; 1 new class + wiring line | P04 `SmsSender`, `MultiSender` |
| S6 | Energy efficiency | 1,000 identical searches | ≥ 20 % less work than without cache | database queries 2,000 → **2** (−99.9 %); time 13.7 s → 1.0 s (`cache-experiment.md`) — queries and CPU time are our proxy for energy; we did not measure joules |
