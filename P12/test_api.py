"""P07-P12: the API through Flask's test client. Four basic tests, then cache, concurrency, idempotency,
read-your-writes and deposit tests."""
import threading
import unittest

from hotel_booking.api import ApiContext, CountingCatalog, CountingStore, ReadYourWrites, Stats, create_app
from hotel_booking.api_cache import AvailabilityCache, InMemoryCache
from hotel_booking.payments.internal import SimulatedCardCompany
from hotel_booking.reservations import BookingService
from hotel_booking.reservations.internal import InMemoryReservationStore
from hotel_booking.rooms.internal import InMemoryRoomCatalog
from hotel_booking.saga import Saga

MAYA = {"guestName": "Maya", "guestEmail": "maya@example.com", "room": "R7", "checkIn": "2026-11-12", "checkOut": "2026-11-14"}
OMAR_R7 = {"guestName": "Omar", "guestEmail": "omar@example.com", "room": "R7", "checkIn": "2026-11-13", "checkOut": "2026-11-15"}


def make(invalidate=True, deposit_mode="none", replica=None, slow_step=0.0, card=None):
    stats = Stats()
    store = CountingStore(InMemoryReservationStore(), stats)
    booking = BookingService(CountingCatalog(InMemoryRoomCatalog(), stats), store, None, slow_step=slow_step)
    card = card or SimulatedCardCompany()
    ctx = ApiContext(booking, AvailabilityCache(InMemoryCache(), stats), stats, replica,
                     Saga(booking, card), None, deposit_mode, invalidate)
    return create_app(ctx), ctx


SEARCH = "/rooms/available?checkIn=2026-11-12&checkOut=2026-11-14"


class BasicApi(unittest.TestCase):          # the four P07 tests
    def setUp(self):
        self.app, self.ctx = make()
        self.c = self.app.test_client()

    def test_1_search_200(self):
        r = self.c.get(SEARCH)
        self.assertEqual(r.status_code, 200)
        self.assertEqual([x["id"] for x in r.json["rooms"]], ["R7", "R8"])

    def test_2_book_201_then_409(self):
        r = self.c.post("/reservations", json=MAYA)
        self.assertEqual((r.status_code, r.json["id"], r.headers["Location"]), (201, "R101", "/reservations/R101"))
        self.assertEqual(self.app.test_client().post("/reservations", json=OMAR_R7).status_code, 409)

    def test_3_wrong_dates_400(self):
        self.assertEqual(self.c.post("/reservations", json={**MAYA, "checkOut": "2026-11-10"}).status_code, 400)
        self.assertEqual(self.c.post("/reservations", json={"guestName": "x"}).status_code, 400)
        self.assertEqual(self.c.get("/rooms/available?checkIn=nope&checkOut=2026-11-14").status_code, 400)

    def test_4_cancel_204_then_404(self):
        rid = self.c.post("/reservations", json=MAYA).json["id"]
        self.assertEqual(self.c.delete(f"/reservations/{rid}").status_code, 204)
        self.assertEqual(self.c.delete(f"/reservations/{rid}").status_code, 404)

    def test_5_search_paging(self):
        r = self.c.get(SEARCH + "&limit=1")
        self.assertEqual(([x["id"] for x in r.json["rooms"]], r.json["next"]), (["R7"], "R7"))
        r = self.c.get(SEARCH + "&limit=1&after=R7")
        self.assertEqual(([x["id"] for x in r.json["rooms"]], r.json["next"]), (["R8"], None))


class CacheTests(unittest.TestCase):         # P08
    def test_6_cache_serves_repeated_searches_with_two_queries(self):
        app, ctx = make()
        c = app.test_client()
        for _ in range(1000):
            c.get(SEARCH)
        s = ctx.stats.snapshot()
        self.assertEqual((s["searches"], s["cache_hits"], s["cache_misses"], s["db_queries"]), (1000, 999, 1, 2))

    def test_7_without_invalidation_the_result_is_stale_but_booking_still_says_409(self):
        app, ctx = make(invalidate=False)
        c = app.test_client()
        c.get(SEARCH)
        c.post("/reservations", json=MAYA)
        self.assertIn("R7", [x["id"] for x in c.get(SEARCH).json["rooms"]])           # stale!
        self.assertEqual(c.post("/reservations", json=OMAR_R7).status_code, 409)     # booking reads the database

    def test_8_every_change_invalidates_the_cache(self):
        app, ctx = make()
        c = app.test_client()
        c.get(SEARCH)
        rid = c.post("/reservations", json=MAYA).json["id"]
        self.assertEqual([x["id"] for x in c.get(SEARCH).json["rooms"]], ["R8"])
        c.delete(f"/reservations/{rid}")
        self.assertEqual([x["id"] for x in c.get(SEARCH).json["rooms"]], ["R7", "R8"])


class ConcurrencyTests(unittest.TestCase):   # P09
    def _race(self, app, bodies, headers=None):
        out = []
        def go(b):
            out.append(app.test_client().post("/reservations", json=b, headers=headers or {}))
        ts = [threading.Thread(target=go, args=(b,)) for b in bodies]
        [t.start() for t in ts]; [t.join() for t in ts]
        return out

    def test_9_two_guests_one_room_at_the_same_moment(self):
        app, _ = make(slow_step=0.1)
        codes = sorted(r.status_code for r in self._race(app, [MAYA, OMAR_R7]))
        self.assertEqual(codes, [201, 409])

    def test_10_many_guests_one_room(self):
        app, _ = make(slow_step=0.05)
        bodies = [{**MAYA, "guestName": f"G{i}", "guestEmail": f"g{i}@example.com"} for i in range(10)]
        codes = [r.status_code for r in self._race(app, bodies)]
        self.assertEqual((codes.count(201), codes.count(409)), (1, 9))


class IdempotencyTests(unittest.TestCase):   # P11
    def test_11_retry_with_same_key_gets_the_first_answer(self):
        app, _ = make()
        first = app.test_client().post("/reservations", json=MAYA, headers={"Idempotency-Key": "k-1"})
        retry = app.test_client().post("/reservations", json=MAYA, headers={"Idempotency-Key": "k-1"})   # reply was lost
        self.assertEqual((first.status_code, retry.status_code), (201, 201))
        self.assertEqual(first.json["id"], retry.json["id"])
        self.assertEqual(retry.headers["Idempotent-Replayed"], "true")

    def test_12_without_a_key_the_retry_is_refused(self):
        app, _ = make()
        self.assertEqual(app.test_client().post("/reservations", json=MAYA).status_code, 201)
        self.assertEqual(app.test_client().post("/reservations", json=MAYA).status_code, 409)

    def test_13_same_key_different_request_is_422(self):
        app, _ = make()
        app.test_client().post("/reservations", json=MAYA, headers={"Idempotency-Key": "k-1"})
        r = app.test_client().post("/reservations", json={**MAYA, "room": "R8"}, headers={"Idempotency-Key": "k-1"})
        self.assertEqual(r.status_code, 422)

    def test_14_two_requests_with_the_same_key_at_once_make_one_booking(self):
        app, ctx = make(slow_step=0.1)
        out = []
        def go():
            out.append(app.test_client().post("/reservations", json=MAYA, headers={"Idempotency-Key": "k-9"}))
        ts = [threading.Thread(target=go) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual([r.status_code for r in out], [201, 201])
        self.assertEqual(len({r.json["id"] for r in out}), 1)


class LaggingReplica:
    """A replica that has not received anything yet."""
    def get(self, rid):
        return None


class ReadYourWritesTests(unittest.TestCase):    # P12
    def test_15_a_stale_replica_hides_the_booking_from_other_guests_only(self):
        app, ctx = make(replica=LaggingReplica())
        maya = app.test_client()
        rid = maya.post("/reservations", json=MAYA).json["id"]
        self.assertEqual(maya.get(f"/reservations/{rid}").status_code, 200)                 # her cookie -> primary
        self.assertEqual(app.test_client().get(f"/reservations/{rid}").status_code, 404)    # no cookie -> replica

    def test_16_the_window_ends_after_five_seconds(self):
        now = [1000.0]
        ryw = ReadYourWrites(clock=lambda: now[0])
        stamp = ryw.stamp()
        now[0] += 4.9
        self.assertTrue(ryw.use_primary(stamp))
        now[0] += 0.2
        self.assertFalse(ryw.use_primary(stamp))
        self.assertFalse(ryw.use_primary("garbage"))


class DepositTests(unittest.TestCase):           # P12b/P12c through the API
    def test_17_saga_books_and_takes_the_deposit(self):
        app, _ = make(deposit_mode="saga")
        r = app.test_client().post("/reservations", json=MAYA)
        self.assertEqual((r.status_code, r.json["status"], r.json["depositEur"]), (201, "Confirmed", 240))

    def test_18_declined_card_is_402_and_the_room_is_free_again(self):
        app, _ = make(deposit_mode="saga", card=SimulatedCardCompany(decline_emails=["maya@example.com"]))
        c = app.test_client()
        self.assertEqual(c.post("/reservations", json=MAYA).status_code, 402)
        self.assertEqual(c.post("/reservations", json=OMAR_R7).status_code, 201)


class SpecialRequestTests(unittest.TestCase):    # P12c step 5
    def test_19_accepted_refused_and_clash(self):
        app, _ = make()
        c = app.test_client()
        rid = c.post("/reservations", json=MAYA).json["id"]
        edit = lambda text, vec: c.patch(f"/reservations/{rid}/special-request", json={"text": text, "vector": vec})
        self.assertEqual(edit("late arrival", {"tablet": 1}).status_code, 200)       # newer: accepted
        self.assertEqual(edit("old text", {"tablet": 0}).status_code, 409)           # out of date: refused
        r = edit("quiet room", {"desk": 1})                                          # concurrent: clash kept
        self.assertEqual((r.status_code, r.json["result"]), (202, "clash"))
        self.assertEqual(r.json["specialRequest"], "late arrival")
        clash = c.get("/clashes").json
        self.assertEqual((len(clash), clash[0]["other_value"]), (1, "quiet room"))


if __name__ == "__main__":
    unittest.main()
