# Capacity estimate (P07)

## Assumptions (fictional hotel, stated on purpose so they can be challenged)
- 40 rooms, 90 % full over a year, average stay 2 nights.
- Peak: 200 guests search within one minute (S1).
- A search returns at most 40 rooms of ~100 bytes. A booking request/response is ~1 KB.
- One reservation row is ~200 bytes.

## Calculations
| Quantity | Calculation | Result |
|----------|-------------|--------|
| Peak searches per second | 200 / 60 | **≈ 3.3 / s** |
| Database questions per second, one question per room (the P07 design) | 3.3 × 40 | **≈ 133 / s** |
| Bookings per year | 40 rooms × 365 × 0.9 / 2 nights | **≈ 6,570** |
| Storage per year | 6,570 × 200 B | **≈ 1.3 MB**; 5 years ≈ 6.6 MB |
| Search bandwidth at peak | 3.3 × 4 KB | **≈ 13 KB/s ≈ 0.1 Mbit/s** |

Conclusion: storage and bandwidth are tiny. **The search is the busiest part**, and it is read-mostly, so it is the one to measure and cache (P08). Writes are rare (a few per minute) but they are where correctness lives (P09).

Our implementation asks the database **two set-based questions per search** (all rooms, booked rooms), not one per room, so the real load is 2 queries per search.

## To measure later — answered in P08
- [x] Average and p95 of a search: no cache avg 13.71 ms / p95 18.94 ms; with cache avg 1.03 ms / p95 1.14 ms (`cache-experiment.md`).
- [x] Database queries per 1,000 searches: 2,000 → 2.
- [ ] Behaviour with more than one app copy: P09 (race), P12 (replica).
