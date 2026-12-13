"""Tests against real PostgreSQL (and Redis). Skipped unless the environment variables are set:
   HOTEL_TEST_DB, HOTEL_TEST_PAYMENTS_DB  (and REDIS_URL, BROKER_URL for the Redis tests).
WARNING: they empty the tables of that database."""
import os
import threading
import unittest
from datetime import date

import psycopg

from hotel_booking.api_cache import AvailabilityCache, RedisCache
from hotel_booking.api import Stats
from hotel_booking.notifications.internal import (EmailSender, EmailService, OutboxRelay, PostgresEmailLog, RedisBroker)
from hotel_booking.payments.internal import SimulatedCardCompany
from hotel_booking.reservations import Accepted, BookingService, Unavailable
from hotel_booking.reservations.internal import PostgresReservationStore
from hotel_booking.rooms.internal import PostgresRoomCatalog
from hotel_booking.saga import Saga, SimulatedCrash
from hotel_booking.twophase import TwoPhaseBooking

DB, PAY = os.environ.get("HOTEL_TEST_DB"), os.environ.get("HOTEL_TEST_PAYMENTS_DB")
d = lambda day: date(2026, 11, day)


def reset():
    with psycopg.connect(DB, autocommit=True) as c:
        c.execute("TRUNCATE reservations, idempotency_keys, decisions, outbox, saga_runs, emails, intray, clashes")
        c.execute("ALTER SEQUENCE reservation_id_seq RESTART WITH 101")
        for (gid,) in c.execute("SELECT gid FROM pg_prepared_xacts").fetchall():
            c.execute(f"ROLLBACK PREPARED '{gid}'")
    if PAY:
        with psycopg.connect(PAY, autocommit=True) as c:
            for (gid,) in c.execute("SELECT gid FROM pg_prepared_xacts").fetchall():
                c.execute(f"ROLLBACK PREPARED '{gid}'")
            c.execute("TRUNCATE payments")


def service(**kw):
    return BookingService(PostgresRoomCatalog(DB), PostgresReservationStore(DB), None, **kw)


@unittest.skipUnless(DB, "set HOTEL_TEST_DB to run the PostgreSQL tests")
class PostgresTests(unittest.TestCase):
    def setUp(self):
        reset()

    def test_1_basic_book_clash_cancel(self):
        s = service()
        self.assertEqual(s.reserve("Maya", "m@e.com", "R7", d(12), d(14)).reservation_id, "R101")
        self.assertIsInstance(s.reserve("Omar", "o@e.com", "R7", d(13), d(15)), Unavailable)
        self.assertEqual([r.id for r in s.search(d(12), d(14))], ["R8"])
        self.assertTrue(s.cancel("R101"))
        self.assertEqual([r.id for r in s.search(d(12), d(14))], ["R7", "R8"])

    def test_2_the_database_itself_refuses_a_double_booking_even_with_raw_sql(self):
        service().reserve("Maya", "m@e.com", "R7", d(12), d(14))
        with psycopg.connect(DB, autocommit=True) as c, self.assertRaises(psycopg.errors.ExclusionViolation):
            c.execute("INSERT INTO reservations (id, guest_name, guest_email, room, check_in, check_out, status) "
                      "VALUES ('X1','Omar','o@e.com','R7','2026-11-13','2026-11-15','Confirmed')")

    def test_3_race_between_two_app_copies_one_wins(self):
        results = []
        def go(name):                                   # each thread = its own service = like its own app instance
            results.append(service(slow_step=0.2).reserve(name, f"{name}@e.com", "R7", d(12), d(14)))
        ts = [threading.Thread(target=go, args=(n,)) for n in ("Maya", "Omar")]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sorted(type(r).__name__ for r in results), ["Accepted", "Unavailable"])

    def test_4_same_key_at_once_makes_one_booking(self):
        out = []
        def go():
            out.append(service(slow_step=0.2).reserve("Maya", "m@e.com", "R7", d(12), d(14), idem=("k-1", "h1")))
        ts = [threading.Thread(target=go) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertTrue(all(isinstance(r, Accepted) for r in out))
        self.assertEqual(len({r.reservation_id for r in out}), 1)
        self.assertEqual(sorted(r.replayed for r in out), [False, True])

    def test_5_key_reuse_with_other_request_is_a_conflict(self):
        s = service()
        s.reserve("Maya", "m@e.com", "R7", d(12), d(14), idem=("k-1", "h1"))
        self.assertEqual(type(s.reserve("Maya", "m@e.com", "R8", d(12), d(14), idem=("k-1", "h2"))).__name__, "KeyConflict")

    def test_6_note_and_booking_are_one_transaction(self):
        s = service(use_outbox=True)
        s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        s.reserve("Omar", "o@e.com", "R7", d(13), d(15))            # refused: must leave no note
        self.assertEqual(len(s.store.fetch_unpublished()), 1)

    def test_7_outbox_relay_email_service_with_duplicate_skipped(self):
        s = service(use_outbox=True)
        s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        from hotel_booking.notifications.internal import InMemoryBroker
        broker, sender = InMemoryBroker(), EmailSender()
        relay = OutboxRelay(s.store, broker)
        relay.crash_before_mark = True
        with self.assertRaises(RuntimeError):
            relay.run_once()
        relay.crash_before_mark = False
        relay.run_once()
        svc = EmailService(broker, PostgresEmailLog(DB), sender)
        svc.run_once()
        self.assertEqual((len(sender.sent), svc.duplicates_skipped), (1, 1))
        with psycopg.connect(DB) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM emails").fetchone()[0], 1)

    def test_8_saga_crash_recover_and_refund_in_tray(self):
        s = service(use_outbox=True)
        def crash(): raise SimulatedCrash()
        saga = Saga(s, SimulatedCardCompany(), crash_at="after-charge", on_crash=crash)
        with self.assertRaises(SimulatedCrash):
            saga.book("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertEqual(s.get("R101").status, "Pending")
        saga.crash_at = None
        self.assertEqual(saga.recover()["completed"], ["R101"])
        self.assertEqual(s.get("R101").status, "Confirmed")
        # a refused refund
        card = SimulatedCardCompany(refuse_refunds=True)
        saga2 = Saga(s, card, hold_seconds=0, crash_at="after-charge", on_crash=crash)
        with self.assertRaises(SimulatedCrash):
            saga2.book("Omar", "o@e.com", "R8", d(12), d(14))
        saga2.crash_at = None
        self.assertEqual(saga2.recover()["needs_human"], ["R102"])
        self.assertEqual(s.store.intray()[0]["reservation_id"], "R102")

    def test_9_special_request_clash_is_stored(self):
        s = service()
        s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertEqual(s.edit_special_request("R101", "late arrival", {"tablet": 1})[0], "accepted")
        self.assertEqual(s.edit_special_request("R101", "old", {"tablet": 0})[0], "refused")
        self.assertEqual(s.edit_special_request("R101", "quiet", {"desk": 1})[0], "clash")
        self.assertEqual(s.store.clashes()[0]["other_value"], "quiet")


@unittest.skipUnless(DB and PAY, "set HOTEL_TEST_DB and HOTEL_TEST_PAYMENTS_DB to run the two-phase tests")
class TwoPhaseTests(unittest.TestCase):
    def setUp(self):
        reset()
        self.tp = TwoPhaseBooking(DB, PAY)
        self.s = service()

    def _payments(self):
        with psycopg.connect(PAY) as c:
            return c.execute("SELECT reservation_id, amount_eur FROM payments").fetchall()

    def test_10_booking_and_deposit_commit_together(self):
        r = self.tp.book(self.s, "Maya", "m@e.com", "R7", d(12), d(14), 240)
        self.assertEqual(self.s.get(r.reservation_id).status, "Confirmed")
        self.assertEqual(self._payments(), [("R101", 240)])

    def test_11_a_refused_booking_leaves_no_payment(self):
        self.tp.book(self.s, "Maya", "m@e.com", "R7", d(12), d(14), 240)
        self.assertIsInstance(self.tp.book(self.s, "Omar", "o@e.com", "R7", d(13), d(15), 240), Unavailable)
        self.assertEqual(self._payments(), [("R101", 240)])

    def test_12_crash_between_the_phases_then_recovery_commits_both(self):
        self.tp.book(self.s, "Maya", "m@e.com", "R7", d(12), d(14), 240, crash_after_prepare=True)
        self.assertIsNone(self.s.get("R101"))                      # not visible: stuck as a prepared transaction
        self.assertEqual(self._payments(), [])
        self.assertEqual(self.tp.recover(), ["R101:commit"])
        self.assertEqual(self.s.get("R101").status, "Confirmed")
        self.assertEqual(self._payments(), [("R101", 240)])

    def test_13_without_a_decision_recovery_rolls_back(self):
        with psycopg.connect(DB, autocommit=True) as h, psycopg.connect(PAY, autocommit=True) as p:
            h.execute("BEGIN"); h.execute("INSERT INTO reservations (id, guest_name, guest_email, room, check_in, check_out, status) "
                                          "VALUES ('R500','M','m@e.com','R7','2026-11-12','2026-11-14','Confirmed')")
            h.execute("PREPARE TRANSACTION 'h-R500'")
            p.execute("BEGIN"); p.execute("INSERT INTO payments (reservation_id, amount_eur, status) VALUES ('R500',240,'Charged')")
            p.execute("PREPARE TRANSACTION 'p-R500'")
        self.assertEqual(self.tp.recover(), ["R500:rollback"])
        self.assertIsNone(self.s.get("R500"))
        self.assertEqual(self._payments(), [])


@unittest.skipUnless(DB and os.environ.get("REDIS_URL") and os.environ.get("BROKER_URL"), "set REDIS_URL and BROKER_URL")
class RedisTests(unittest.TestCase):
    def setUp(self):
        reset()
        RedisCache(os.environ["REDIS_URL"]).clear()
        import redis
        redis.Redis.from_url(os.environ["BROKER_URL"]).delete("notes")

    def test_14_cache_aside_and_version_bump(self):
        stats = Stats()
        cache = AvailabilityCache(RedisCache(os.environ["REDIS_URL"]), stats)
        loads = []
        loader = lambda: loads.append(1) or [{"id": "R7"}]
        cache.get_or_load("2026-11-12", "2026-11-14", loader)
        cache.get_or_load("2026-11-12", "2026-11-14", loader)
        self.assertEqual((len(loads), stats.snapshot()["cache_hits"]), (1, 1))
        cache.invalidate()
        cache.get_or_load("2026-11-12", "2026-11-14", loader)
        self.assertEqual(len(loads), 2)

    def test_15_redis_stream_delivers_unacknowledged_messages_again(self):
        broker = RedisBroker(os.environ["BROKER_URL"])
        broker.publish("notes", {"reservation_id": "R101", "guest_name": "Maya", "guest_email": "m@e.com",
                                 "room": "R7", "check_in": "2026-11-12", "check_out": "2026-11-14"})
        first = broker.read("notes", "g1", "c1")
        again = broker.read("notes", "g1", "c1")                   # never acknowledged -> comes again
        self.assertEqual((len(first), len(again)), (1, 1))
        broker.ack("notes", "g1", again[0][0])
        self.assertEqual(broker.read("notes", "g1", "c1"), [])


if __name__ == "__main__":
    unittest.main()
