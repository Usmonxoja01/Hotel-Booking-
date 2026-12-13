"""P12b step 4: the same job (a booking and a deposit) done 200 times with one database transaction on one
database, and 200 times with two-phase commit on two databases.
   HOTEL_DB=... HOTEL_PAYMENTS_DB=... python tools/twophase_cost.py"""
import os
import statistics
import time
from datetime import date, timedelta

import psycopg

H, P = os.environ["HOTEL_DB"], os.environ["HOTEL_PAYMENTS_DB"]
N = 200
base = date(2030, 1, 1)


def timed(fn):
    ts = []
    for i in range(N):
        t = time.perf_counter()
        fn(i)
        ts.append((time.perf_counter() - t) * 1000)
    ts.sort()
    return statistics.mean(ts), ts[int(N * 0.95) - 1]


def one_db(i):
    with psycopg.connect(H) as c:
        c.execute("INSERT INTO reservations (id, guest_name, guest_email, room, check_in, check_out, status) "
                  "VALUES (%s,'G','g@e.com','R7',%s,%s,'Confirmed')", (f"A{i}", base + timedelta(i * 2), base + timedelta(i * 2 + 1)))
        c.execute("INSERT INTO decisions (gid, decision) VALUES (%s, 'commit')", (f"a{i}",))   # stands in for the second write


def two_pc(i):
    h, p = psycopg.connect(H, autocommit=True), psycopg.connect(P, autocommit=True)
    h.execute("BEGIN")
    h.execute("INSERT INTO reservations (id, guest_name, guest_email, room, check_in, check_out, status) "
              "VALUES (%s,'G','g@e.com','R8',%s,%s,'Confirmed')", (f"B{i}", base + timedelta(i * 2), base + timedelta(i * 2 + 1)))
    h.execute(f"PREPARE TRANSACTION 'h-B{i}'")
    p.execute("BEGIN")
    p.execute("INSERT INTO payments (reservation_id, amount_eur, status) VALUES (%s,120,'Charged')", (f"B{i}",))
    p.execute(f"PREPARE TRANSACTION 'p-B{i}'")
    h.execute("INSERT INTO decisions (gid, decision) VALUES (%s,'commit')", (f"B{i}",))
    h.execute(f"COMMIT PREPARED 'h-B{i}'")
    p.execute(f"COMMIT PREPARED 'p-B{i}'")
    h.close(); p.close()


if __name__ == "__main__":
    with psycopg.connect(H, autocommit=True) as c:
        c.execute("TRUNCATE reservations, decisions")
    with psycopg.connect(P, autocommit=True) as c:
        c.execute("TRUNCATE payments")
    a, b = timed(one_db), timed(two_pc)
    print(f"one database, one COMMIT     : average {a[0]:.2f} ms, p95 {a[1]:.2f} ms  ({N} bookings)")
    print(f"two databases, two-phase     : average {b[0]:.2f} ms, p95 {b[1]:.2f} ms  ({N} bookings)")
    print(f"two-phase costs {b[0] / a[0]:.1f}x the time per booking")
    with psycopg.connect(H, autocommit=True) as c:
        c.execute("TRUNCATE reservations, decisions")
    with psycopg.connect(P, autocommit=True) as c:
        c.execute("TRUNCATE payments")
