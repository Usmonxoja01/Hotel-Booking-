"""P09 steps 5 and 6: what does a guard row cost? Two writers fight over one guard row.
 - FOR UPDATE: the second writer WAITS until the first commits.
 - optimistic version: nobody waits, the loser's UPDATE changes 0 rows and it RETRIES.
   HOTEL_DB=postgresql://... python tools/lock_experiment.py"""
import os
import threading
import time

import psycopg

DSN = os.environ["HOTEL_DB"]
HOLD = 0.5      # seconds the first writer works while holding the row


def setup():
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("DROP TABLE IF EXISTS guard")
        c.execute("CREATE TABLE guard (room text PRIMARY KEY, version int NOT NULL DEFAULT 0)")
        c.execute("INSERT INTO guard VALUES ('R7', 0)")


def pessimistic():
    waits = {}
    def writer(name, start_delay):
        time.sleep(start_delay)
        t = time.perf_counter()
        with psycopg.connect(DSN) as c:
            c.execute("SELECT * FROM guard WHERE room = 'R7' FOR UPDATE")
            waits[name] = time.perf_counter() - t
            time.sleep(HOLD)                                 # check overlaps + insert the booking
    ts = [threading.Thread(target=writer, args=("first", 0)), threading.Thread(target=writer, args=("second", 0.05))]
    [t.start() for t in ts]; [t.join() for t in ts]
    return waits


def optimistic():
    retries = {"first": 0, "second": 0}
    def writer(name, start_delay):
        time.sleep(start_delay)
        while True:
            with psycopg.connect(DSN) as c:
                v = c.execute("SELECT version FROM guard WHERE room = 'R7'").fetchone()[0]
                time.sleep(HOLD)                             # check overlaps + prepare the booking
                n = c.execute("UPDATE guard SET version = version + 1 WHERE room = 'R7' AND version = %s", (v,)).rowcount
                if n == 1:
                    return
            retries[name] += 1                               # somebody changed the row first: start again
    ts = [threading.Thread(target=writer, args=("first", 0)), threading.Thread(target=writer, args=("second", 0.05))]
    t0 = time.perf_counter()
    [t.start() for t in ts]; [t.join() for t in ts]
    return retries, time.perf_counter() - t0


if __name__ == "__main__":
    setup()
    w = pessimistic()
    print(f"FOR UPDATE   : first waited {w['first'] * 1000:.0f} ms, second waited {w['second'] * 1000:.0f} ms (blocked until the first committed)")
    r, total = optimistic()
    print(f"optimistic   : retries {r}, both finished after {total * 1000:.0f} ms (nobody blocked, one redid the work)")
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("DROP TABLE guard")
