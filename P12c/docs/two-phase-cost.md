# What a promise costs (P12b step 4)
`python tools/twophase_cost.py` — the same job, 200 times each, local PostgreSQL 16 in the sandbox (both databases on one server; **across a network the gap is larger**).

| Way | Average | p95 |
|-----|--------:|----:|
| One database, one `COMMIT` | 5.87 ms | 7.05 ms |
| Two databases, two-phase commit | 14.39 ms | 23.09 ms |

Two-phase costs about **2.5×** the time per booking here: extra round trips (two `PREPARE`, a decision write, two `COMMIT PREPARED`) and two forced disk flushes per database. It also holds locks across all of them (see `two-databases.md`).
