"""P12c: outbox, relay, email service, saga, crash and recovery."""
import unittest
from datetime import date

from hotel_booking.notifications.internal import (EmailSender, EmailService, InMemoryBroker, InMemoryEmailLog,
                                                  OutboxRelay, QueueNotifier)
from hotel_booking.notifications import Confirmation
from hotel_booking.payments.internal import SimulatedCardCompany
from hotel_booking.reservations import Accepted, BookingService
from hotel_booking.reservations.internal import InMemoryReservationStore
from hotel_booking.rooms.internal import InMemoryRoomCatalog
from hotel_booking.saga import PaymentFailed, Saga, SimulatedCrash


def d(day):
    return date(2026, 11, day)


def crash():
    raise SimulatedCrash()


def setup(card=None, hold=900, crash_at=None):
    store = InMemoryReservationStore()
    booking = BookingService(InMemoryRoomCatalog(), store, None, use_outbox=True)
    card = card or SimulatedCardCompany()
    saga = Saga(booking, card, hold_seconds=hold, crash_at=crash_at, on_crash=crash)
    return store, booking, card, saga


class OutboxTests(unittest.TestCase):
    def test_1_the_note_is_written_with_the_booking(self):
        store = InMemoryReservationStore()
        booking = BookingService(InMemoryRoomCatalog(), store, None, use_outbox=True)
        booking.reserve("Maya", "maya@example.com", "R7", d(12), d(14))
        self.assertEqual(len(store.fetch_unpublished()), 1)

    def test_2_relay_and_email_service_deliver_once(self):
        store = InMemoryReservationStore()
        booking = BookingService(InMemoryRoomCatalog(), store, None, use_outbox=True)
        booking.reserve("Maya", "maya@example.com", "R7", d(12), d(14))
        broker, log, sender = InMemoryBroker(), InMemoryEmailLog(), EmailSender()
        self.assertEqual(OutboxRelay(store, broker).run_once(), 1)
        svc = EmailService(broker, log, sender)
        self.assertEqual(svc.run_once(), 1)
        self.assertEqual(svc.run_once(), 0)                    # acknowledged: not delivered again
        self.assertEqual([m.reservation_id for m in sender.sent], ["R101"])

    def test_3_crash_between_publish_and_mark_publishes_twice_but_one_email_is_sent(self):
        store = InMemoryReservationStore()
        booking = BookingService(InMemoryRoomCatalog(), store, None, use_outbox=True)
        booking.reserve("Maya", "maya@example.com", "R7", d(12), d(14))
        broker, log, sender = InMemoryBroker(), InMemoryEmailLog(), EmailSender()
        relay = OutboxRelay(store, broker)
        relay.crash_before_mark = True
        with self.assertRaises(RuntimeError):
            relay.run_once()                                   # published, never marked
        relay.crash_before_mark = False
        relay.run_once()                                       # the note is published again
        self.assertEqual(len(broker.streams["notes"]), 2)
        svc = EmailService(broker, log, sender)
        svc.run_once()
        self.assertEqual(len(sender.sent), 1)
        self.assertEqual(svc.duplicates_skipped, 1)

    def test_4_the_note_survives_a_dead_app_the_in_memory_queue_does_not(self):
        store = InMemoryReservationStore()
        BookingService(InMemoryRoomCatalog(), store, None, use_outbox=True).reserve("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertEqual(len(store.fetch_unpublished()), 1)    # still there for the next relay to find

    def test_5_the_bounded_queue_drops_when_full(self):
        class Stuck:
            def send(self, m):
                import time; time.sleep(5)
        q = QueueNotifier(Stuck(), max_size=1)
        msg = Confirmation("R1", "A", "a@b.c", "R7", "2026-11-12", "2026-11-14")
        for _ in range(5):
            q.send(msg)
        self.assertGreaterEqual(q.dropped, 3)
        q.close()


class SagaTests(unittest.TestCase):
    def test_6_hold_charge_confirm(self):
        store, booking, card, saga = setup()
        r = saga.book("Maya", "maya@example.com", "R7", d(12), d(14))
        self.assertEqual((r.status, booking.get(r.reservation_id).status), ("Confirmed", "Confirmed"))
        self.assertEqual(card.lookup(r.reservation_id), f"pay-{r.reservation_id}")
        self.assertEqual(len(store.fetch_unpublished()), 1)

    def test_7_declined_card_lets_the_room_go(self):
        store, booking, card, saga = setup(SimulatedCardCompany(decline_emails=["maya@example.com"]))
        self.assertIsInstance(saga.book("Maya", "maya@example.com", "R7", d(12), d(14)), PaymentFailed)
        self.assertEqual([r.id for r in booking.search(d(12), d(14))], ["R7", "R8"])
        self.assertEqual(store.fetch_unpublished(), [])        # no confirmation for a failed booking

    def test_8_crash_after_the_charge_then_recovery_finishes_the_booking(self):
        store, booking, card, saga = setup(crash_at="after-charge")
        with self.assertRaises(SimulatedCrash):
            saga.book("Maya", "maya@example.com", "R7", d(12), d(14))
        self.assertEqual(booking.get("R101").status, "Pending")            # room held, money taken, not confirmed
        saga.crash_at = None                                                 # the app is started again
        self.assertEqual(saga.recover()["completed"], ["R101"])
        self.assertEqual(booking.get("R101").status, "Confirmed")
        self.assertEqual(len(card.__dict__["_books"]["charges"]), 1)         # charged once, not twice

    def test_9_expired_hold_is_refunded(self):
        store, booking, card, saga = setup(crash_at="after-charge", hold=0)
        with self.assertRaises(SimulatedCrash):
            saga.book("Maya", "maya@example.com", "R7", d(12), d(14))
        saga.crash_at = None
        out = saga.recover()
        self.assertEqual(out["compensated"], ["R101"])
        self.assertTrue(card.is_refunded("pay-R101"))
        self.assertEqual([r.id for r in booking.search(d(12), d(14))], ["R7", "R8"])

    def test_10_refused_refund_lands_in_the_in_tray(self):
        card = SimulatedCardCompany(refuse_refunds=True)
        store, booking, card, saga = setup(card, hold=0, crash_at="after-charge")
        with self.assertRaises(SimulatedCrash):
            saga.book("Maya", "maya@example.com", "R7", d(12), d(14))
        saga.crash_at = None
        self.assertEqual(saga.recover()["needs_human"], ["R101"])
        tray = store.intray()
        self.assertEqual((len(tray), tray[0]["kind"], tray[0]["reservation_id"]), (1, "refund-refused", "R101"))


if __name__ == "__main__":
    unittest.main()
