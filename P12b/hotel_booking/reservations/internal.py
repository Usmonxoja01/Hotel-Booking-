"""Reservations context: internal code (the two stores). Only the wiring and the tests may import this."""
import copy
import threading
import time
from datetime import date

import psycopg
from psycopg.types.json import Jsonb

from ..db import connect
from .domain import KeyReused, OverlapRejected, Reservation

COLS = "id, guest_name, guest_email, room, check_in, check_out, status, special_request, special_vector"


def _overlaps(a_in: date, a_out: date, b_in: date, b_out: date) -> bool:
    return a_in < b_out and b_in < a_out          # check-out day is free for the next guest


class InMemoryReservationStore:
    """P03 list store. The check-and-save happens under one lock (P09 step 3): safe inside ONE process only."""

    def __init__(self, first_id: int = 101):
        self._lock = threading.RLock()
        self._next = first_id
        self._by_id: dict[str, Reservation] = {}
        self._keys: dict[str, tuple[str, str]] = {}
        self.outbox: list[dict] = []                 # {"id", "payload", "published"}
        self.saga: dict[str, dict] = {}
        self._intray: list[dict] = []
        self._clashes: list[dict] = []

    def next_id(self) -> str:
        with self._lock:
            n, self._next = self._next, self._next + 1
            return f"R{n}"

    def save(self, res, idem=None, note=None, saga_state=None):
        with self._lock:
            if idem and idem[0] in self._keys:
                rid, h = self._keys[idem[0]]
                if h != idem[1]:
                    raise KeyReused()
                return copy.deepcopy(self._by_id[rid]), True
            for r in self._by_id.values():
                if r.room == res.room and r.status != "Cancelled" and _overlaps(r.check_in, r.check_out, res.check_in, res.check_out):
                    raise OverlapRejected()
            self._by_id[res.id] = copy.deepcopy(res)
            if idem:
                self._keys[idem[0]] = (res.id, idem[1])
            if note:
                self._add_note(note)
            if saga_state:
                self.saga[res.id] = {"state": saga_state, "payment_ref": None, "started": time.time()}
            return copy.deepcopy(res), False

    def _add_note(self, note):
        self.outbox.append({"id": len(self.outbox) + 1, "payload": note, "published": False})

    def find_by_key(self, key):
        with self._lock:
            return self._keys.get(key)

    def get(self, rid):
        with self._lock:
            r = self._by_id.get(rid)
            return copy.deepcopy(r) if r else None

    def cancel(self, rid):
        with self._lock:
            r = self._by_id.get(rid)
            if r is None or r.status == "Cancelled":
                return False
            r.status = "Cancelled"
            return True

    def booked_rooms(self, check_in, check_out):
        with self._lock:
            return {r.room for r in self._by_id.values()
                    if r.status != "Cancelled" and _overlaps(r.check_in, r.check_out, check_in, check_out)}

    # ----- saga -----
    def confirm(self, rid, note=None) -> bool:
        with self._lock:
            r = self._by_id.get(rid)
            if r is None or r.status != "Pending":
                return False
            r.status = "Confirmed"
            self.saga.get(rid, {}).update(state="Done")
            if note:
                self._add_note(note)
            return True

    def release(self, rid, state="Declined") -> bool:
        with self._lock:
            r = self._by_id.get(rid)
            if r is None or r.status != "Pending":
                return False
            r.status = "Cancelled"
            self.saga.get(rid, {}).update(state=state)
            return True

    def set_saga_state(self, rid, state, payment_ref=None):
        with self._lock:
            s = self.saga.setdefault(rid, {"state": state, "payment_ref": None, "started": time.time()})
            s["state"] = state
            if payment_ref:
                s["payment_ref"] = payment_ref

    def open_sagas(self):
        with self._lock:
            return [{"reservation_id": rid, "state": s["state"], "payment_ref": s["payment_ref"],
                     "age_seconds": time.time() - s["started"]}
                    for rid, s in self.saga.items() if s["state"] in ("Held", "Charged")]

    def add_intray(self, kind, rid, detail):
        with self._lock:
            self._intray.append({"kind": kind, "reservation_id": rid, "detail": detail})

    def intray(self):
        return list(self._intray)

    # ----- outbox source -----
    def fetch_unpublished(self, limit=100):
        with self._lock:
            return [(o["id"], o["payload"]) for o in self.outbox if not o["published"]][:limit]

    def mark_published(self, outbox_id):
        with self._lock:
            for o in self.outbox:
                if o["id"] == outbox_id:
                    o["published"] = True

    # ----- special request / clashes -----
    def set_special_request(self, rid, text, vector):
        with self._lock:
            r = self._by_id[rid]
            r.special_request, r.special_vector = text, dict(vector)

    def add_clash(self, rid, kept, kept_vec, other, other_vec):
        with self._lock:
            self._clashes.append({"reservation_id": rid, "kept_value": kept, "kept_vector": dict(kept_vec),
                                  "other_value": other, "other_vector": dict(other_vec)})

    def clashes(self):
        return list(self._clashes)


class PostgresReservationStore:
    """P07+: reads and writes the tables of db/init.sql. The rule itself is the exclusion constraint (P09)."""

    def __init__(self, dsn: str):
        self._dsn = dsn

    def _conn(self):
        return connect(self._dsn)

    @staticmethod
    def _row(row) -> Reservation:
        return Reservation(*row[:6], status=row[6], special_request=row[7], special_vector=row[8] or {})

    def next_id(self):
        with self._conn() as c:
            return c.execute("SELECT 'R' || nextval('reservation_id_seq')").fetchone()[0]

    def save(self, res, idem=None, note=None, saga_state=None):
        with self._conn() as c:
            try:
                with c.transaction():
                    if idem:   # 1. claim the key: a second request with the same key waits here, then collides
                        c.execute("INSERT INTO idempotency_keys (key, request_hash) VALUES (%s, %s)", idem)
                    c.execute(f"INSERT INTO reservations ({COLS}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                              (res.id, res.guest_name, res.guest_email, res.room, res.check_in, res.check_out,
                               res.status, res.special_request, Jsonb(res.special_vector)))
                    if idem:   # 3. remember the answer next to the key
                        c.execute("UPDATE idempotency_keys SET reservation_id = %s WHERE key = %s", (res.id, idem[0]))
                    if note:
                        c.execute("INSERT INTO outbox (topic, payload) VALUES ('notes', %s)", (Jsonb(note),))
                    if saga_state:
                        c.execute("INSERT INTO saga_runs (reservation_id, state) VALUES (%s, %s)", (res.id, saga_state))
            except psycopg.errors.ExclusionViolation:
                raise OverlapRejected()
            except psycopg.errors.UniqueViolation as e:
                if idem and e.diag.table_name == "idempotency_keys":
                    found = self.find_by_key(idem[0])
                    rid, h = found
                    if h != idem[1]:
                        raise KeyReused()
                    return self.get(rid), True
                raise
        return res, False

    def find_by_key(self, key):
        with self._conn() as c:
            row = c.execute("SELECT reservation_id, request_hash FROM idempotency_keys WHERE key = %s", (key,)).fetchone()
        return (row[0], row[1]) if row and row[0] else None

    def get(self, rid):
        with self._conn() as c:
            row = c.execute(f"SELECT {COLS} FROM reservations WHERE id = %s", (rid,)).fetchone()
        return self._row(row) if row else None

    def cancel(self, rid):
        with self._conn() as c:
            return c.execute("UPDATE reservations SET status = 'Cancelled' WHERE id = %s AND status <> 'Cancelled'",
                             (rid,)).rowcount == 1

    def booked_rooms(self, check_in, check_out):
        with self._conn() as c:
            rows = c.execute("SELECT DISTINCT room FROM reservations WHERE status <> 'Cancelled' "
                             "AND daterange(check_in, check_out, '[)') && daterange(%s, %s, '[)')",
                             (check_in, check_out)).fetchall()
        return {r[0] for r in rows}

    # ----- saga -----
    def confirm(self, rid, note=None) -> bool:
        with self._conn() as c, c.transaction():
            n = c.execute("UPDATE reservations SET status = 'Confirmed' WHERE id = %s AND status = 'Pending'", (rid,)).rowcount
            if n != 1:
                return False
            c.execute("UPDATE saga_runs SET state = 'Done', updated_at = now() WHERE reservation_id = %s", (rid,))
            if note:
                c.execute("INSERT INTO outbox (topic, payload) VALUES ('notes', %s)", (Jsonb(note),))
            return True

    def release(self, rid, state="Declined") -> bool:
        with self._conn() as c, c.transaction():
            n = c.execute("UPDATE reservations SET status = 'Cancelled' WHERE id = %s AND status = 'Pending'", (rid,)).rowcount
            if n != 1:
                return False
            c.execute("UPDATE saga_runs SET state = %s, updated_at = now() WHERE reservation_id = %s", (state, rid))
            return True

    def set_saga_state(self, rid, state, payment_ref=None):
        with self._conn() as c:
            c.execute("UPDATE saga_runs SET state = %s, payment_ref = COALESCE(%s, payment_ref), updated_at = now() "
                      "WHERE reservation_id = %s", (state, payment_ref, rid))

    def open_sagas(self):
        with self._conn() as c:
            rows = c.execute("SELECT reservation_id, state, payment_ref, EXTRACT(EPOCH FROM now() - started_at) "
                             "FROM saga_runs WHERE state IN ('Held', 'Charged') ORDER BY started_at").fetchall()
        return [{"reservation_id": r[0], "state": r[1], "payment_ref": r[2], "age_seconds": float(r[3])} for r in rows]

    def add_intray(self, kind, rid, detail):
        with self._conn() as c:
            c.execute("INSERT INTO intray (kind, reservation_id, detail) VALUES (%s,%s,%s)", (kind, rid, detail))

    def intray(self):
        with self._conn() as c:
            rows = c.execute("SELECT kind, reservation_id, detail FROM intray ORDER BY id").fetchall()
        return [{"kind": r[0], "reservation_id": r[1], "detail": r[2]} for r in rows]

    # ----- outbox source -----
    def fetch_unpublished(self, limit=100):
        with self._conn() as c:
            rows = c.execute("SELECT id, payload FROM outbox WHERE NOT published ORDER BY id LIMIT %s", (limit,)).fetchall()
        return [(r[0], r[1]) for r in rows]

    def mark_published(self, outbox_id):
        with self._conn() as c:
            c.execute("UPDATE outbox SET published = true WHERE id = %s", (outbox_id,))

    # ----- special request / clashes -----
    def set_special_request(self, rid, text, vector):
        with self._conn() as c:
            c.execute("UPDATE reservations SET special_request = %s, special_vector = %s WHERE id = %s",
                      (text, Jsonb(vector), rid))

    def add_clash(self, rid, kept, kept_vec, other, other_vec):
        with self._conn() as c:
            c.execute("INSERT INTO clashes (reservation_id, kept_value, kept_vector, other_value, other_vector) "
                      "VALUES (%s,%s,%s,%s,%s)", (rid, kept, Jsonb(kept_vec), other, Jsonb(other_vec)))

    def clashes(self):
        with self._conn() as c:
            rows = c.execute("SELECT reservation_id, kept_value, kept_vector, other_value, other_vector "
                             "FROM clashes ORDER BY id").fetchall()
        return [{"reservation_id": r[0], "kept_value": r[1], "kept_vector": r[2],
                 "other_value": r[3], "other_vector": r[4]} for r in rows]
