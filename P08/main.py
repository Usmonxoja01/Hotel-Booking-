"""Wiring: the only app file that names internal code (P06). Run:  python main.py [--demo | --race | --recover]"""
import logging
import os
import sys
import threading
import time
from datetime import date

from hotel_booking.api import ApiContext, CountingCatalog, CountingStore, Stats, create_app
from hotel_booking.api_cache import AvailabilityCache, InMemoryCache, NoCache, RedisCache
from hotel_booking.notifications.internal import (EmailSender, EmailService, InMemoryBroker, InMemoryEmailLog,
                                                  MultiSender, OutboxRelay, PostgresEmailLog, QueueNotifier,
                                                  RedisBroker, SmsSender)
from hotel_booking.payments.internal import SimulatedCardCompany
from hotel_booking.reservations import BookingService, Accepted
from hotel_booking.reservations.internal import InMemoryReservationStore, PostgresReservationStore
from hotel_booking.rooms.internal import InMemoryRoomCatalog, PostgresRoomCatalog
from hotel_booking.saga import Saga
from hotel_booking.twophase import TwoPhaseBooking

env = os.environ.get


class DelaySender:
    """Experiment aid (P12c step 1): makes the email slow so you can kill the app before it is sent."""
    def __init__(self, inner, seconds):
        self._inner, self._seconds = inner, seconds

    def send(self, message):
        time.sleep(self._seconds)
        self._inner.send(message)


def build():
    stats = Stats()
    db, replica_dsn, pay_dsn = env("HOTEL_DB"), env("HOTEL_REPLICA_DB"), env("HOTEL_PAYMENTS_DB")
    if db:     # P07+: PostgreSQL
        store, catalog, email_log = PostgresReservationStore(db), PostgresRoomCatalog(db), PostgresEmailLog(db)
        replica = PostgresReservationStore(replica_dsn) if replica_dsn else None
    else:      # P03-P06: everything in memory
        store, catalog, email_log, replica = InMemoryReservationStore(), InMemoryRoomCatalog(), InMemoryEmailLog(), None
    store, catalog = CountingStore(store, stats), CountingCatalog(catalog, stats)

    outbox_mode = env("HOTEL_NOTIFY", "outbox") == "outbox"
    sender = MultiSender(EmailSender(), SmsSender())
    if env("HOTEL_EMAIL_DELAY"):
        sender = DelaySender(sender, float(env("HOTEL_EMAIL_DELAY")))
    broker = RedisBroker(env("BROKER_URL")) if env("BROKER_URL") else InMemoryBroker()
    if outbox_mode:                                   # P12c: the note is written in the booking's transaction
        notifier = None
        OutboxRelay(store, broker).start(float(env("HOTEL_RELAY_INTERVAL", "0.2")))
        EmailService(broker, email_log, sender).start()
    else:                                             # P10: bounded in-memory queue
        notifier = QueueNotifier(sender)
    booking = BookingService(catalog, store, notifier, use_outbox=outbox_mode,
                             slow_step=float(env("HOTEL_SLOW_STEP", "0")))

    card = SimulatedCardCompany(env("HOTEL_CARD_FILE"),
                                decline_emails=[e for e in env("HOTEL_CARD_DECLINE", "").split(",") if e],
                                refuse_refunds=env("HOTEL_CARD_REFUSE_REFUNDS") == "1")
    saga = Saga(booking, card, hold_seconds=float(env("HOTEL_HOLD_SECONDS", "900")), crash_at=env("HOTEL_CRASH_AT"))
    twophase = TwoPhaseBooking(db, pay_dsn) if db and pay_dsn else None
    backend = NoCache() if env("HOTEL_CACHE") == "off" else (RedisCache(env("REDIS_URL")) if env("REDIS_URL") else InMemoryCache())
    cache = AvailabilityCache(backend, stats)
    ctx = ApiContext(booking, cache, stats, replica, saga, twophase, env("HOTEL_DEPOSIT_MODE", "none"),
                     invalidate=env("HOTEL_INVALIDATE", "1") == "1")
    return ctx, saga, twophase


def demo():
    store, catalog = InMemoryReservationStore(), InMemoryRoomCatalog()
    svc = BookingService(catalog, store, MultiSender(EmailSender()))
    d = lambda day: date(2026, 11, day)
    free = lambda a, b: ", ".join(r.id for r in svc.search(d(a), d(b))) or "none"
    print(f"1. Free rooms 12-14 Nov: {free(12, 14)}")
    r = svc.reserve("Maya", "maya@example.com", "R7", d(12), d(14))
    print(f"2. Maya books R7 12-14 Nov: Accepted, id {r.reservation_id}")
    r2 = svc.reserve("Omar", "omar@example.com", "R7", d(13), d(15))
    print(f"3. Omar asks R7 13-15 Nov: {type(r2).__name__}")
    print(f"4. Free rooms 12-14 Nov: {free(12, 14)}")
    v = svc.get(r.reservation_id)
    print(f"5. View {v.id}: {v.guest_name}, {v.room}, 12-14 Nov, {v.status}")
    print(f"6. Maya cancels {v.id}: {'Cancelled' if svc.cancel(v.id) else 'Not found'}")
    print(f"7. Free rooms 12-14 Nov: {free(12, 14)}")
    r3 = svc.reserve("Omar", "omar@example.com", "R7", d(13), d(15))
    print(f"8. Omar asks R7 13-15 Nov again: Accepted, id {r3.reservation_id}")
    v = svc.get(r3.reservation_id)
    print(f"9. View {v.id}: {v.guest_name}, {v.room}, 13-15 Nov, {v.status}")


def race():
    """Two guests book R7 at the same moment. The slow step makes both pass the check first."""
    svc = BookingService(InMemoryRoomCatalog(), InMemoryReservationStore(), None, slow_step=0.2)
    results = []
    def go(name):
        results.append(svc.reserve(name, f"{name}@example.com", "R7", date(2026, 11, 12), date(2026, 11, 14)))
    ts = [threading.Thread(target=go, args=(n,)) for n in ("Maya", "Omar")]
    [t.start() for t in ts]; [t.join() for t in ts]
    accepted = sum(isinstance(r, Accepted) for r in results)
    print("Double booking!" if accepted > 1 else f"OK: {accepted} accepted, {len(results) - accepted} refused")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--demo":
        demo()
    elif arg == "--race":
        race()
    else:
        ctx, saga, twophase = build()
        if arg == "--recover" or env("HOTEL_RECOVER", "1") == "1":
            if twophase:
                logging.info("two-phase recovery: %s", twophase.recover())
            logging.info("saga recovery: %s", saga.recover())
        create_app(ctx).run(port=int(env("HOTEL_PORT", "5080")), threaded=True)
