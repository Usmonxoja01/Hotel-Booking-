# One counter per machine — a clash you can see (P12c step 5)
The front desk's tablet may be offline. When two machines edit the same *special request*, "last write wins" would silently throw one edit away. Each edit carries a **version vector**: one counter per machine. `compare(a, b)` says *newer*, *older*, *equal* or **concurrent**.

Real run (`PATCH /reservations/R101/special-request`):
| Edit | Vector sent | Stored vector | Result |
|------|-------------|---------------|--------|
| "late arrival" from the tablet | `{tablet:1}` | `{}` | **accepted** (200): newer |
| "old text" from the tablet | `{tablet:0}` | `{tablet:1}` | **refused** (409): out of date, must not overwrite |
| "quiet room" from the desk | `{desk:1}` | `{tablet:1}` | **clash** (202): neither knew about the other |

The clash is **kept, not decided**: the stored text stays "late arrival", the vector becomes `{desk:1, tablet:1}`, and `GET /clashes` lists both versions for the front desk:
```json
[{"reservation_id":"R101","kept_value":"late arrival","kept_vector":{"tablet":1},
  "other_value":"quiet room","other_vector":{"desk":1}}]
```
Tests: `test_19_accepted_refused_and_clash`, `test_vector_retry.py`.
