# L04 notes
1. **The peak:** 200 guests search within one minute → ≈ 3.3 searches per second (`capacity.md`).
2. **A request's path:** phone → app → (cache) → database → app → phone; the database is the slowest hop.
3. **The risk of a cache:** it can be wrong for a moment (stale); the booking must never trust it.
