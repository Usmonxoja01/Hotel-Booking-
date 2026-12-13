"""P04: the 8 behaviour tests. They use a fake sender, so no real email is ever involved (R6)."""
import unittest
from datetime import date

from hotel_booking.notifications import Confirmation
from hotel_booking.reservations import Accepted, BookingService, Invalid, Unavailable
from hotel_booking.reservations.internal import InMemoryReservationStore
from hotel_booking.rooms.internal import InMemoryRoomCatalog


class FakeSender:
    def __init__(self, fail=False):
        self.sent: list[Confirmation] = []
        self.fail = fail

    def send(self, message):
        if self.fail:
            raise RuntimeError("mail server down")
        self.sent.append(message)


def d(day):
    return date(2026, 11, day)


class BookingServiceTests(unittest.TestCase):
    def setUp(self):
        self.sender = FakeSender()
        self.svc = BookingService(InMemoryRoomCatalog(), InMemoryReservationStore(), self.sender)

    def book(self, name="Maya", room="R7", a=12, b=14):
        return self.svc.reserve(name, f"{name.lower()}@example.com", room, d(a), d(b))

    def test_1_search_lists_free_rooms(self):
        self.assertEqual([r.id for r in self.svc.search(d(12), d(14))], ["R7", "R8"])

    def test_2_book_is_accepted_with_id(self):
        r = self.book()
        self.assertIsInstance(r, Accepted)
        self.assertEqual(r.reservation_id, "R101")

    def test_3_clash_is_refused(self):
        self.book()
        self.assertIsInstance(self.book("Omar", a=13, b=15), Unavailable)

    def test_4_check_out_day_is_free_for_next_guest(self):
        self.book(a=12, b=14)
        self.assertIsInstance(self.book("Omar", a=14, b=16), Accepted)

    def test_5_cancel_frees_the_nights(self):
        r = self.book()
        self.assertTrue(self.svc.cancel(r.reservation_id))
        self.assertEqual([x.id for x in self.svc.search(d(12), d(14))], ["R7", "R8"])
        self.assertFalse(self.svc.cancel(r.reservation_id))

    def test_6_view_shows_the_booking(self):
        r = self.book()
        v = self.svc.get(r.reservation_id)
        self.assertEqual((v.guest_name, v.room, v.status), ("Maya", "R7", "Confirmed"))

    def test_7_wrong_input_is_invalid(self):
        self.assertIsInstance(self.book(a=14, b=12), Invalid)
        self.assertIsInstance(self.book(room="R99"), Invalid)

    def test_8_failed_email_never_loses_a_booking(self):
        svc = BookingService(InMemoryRoomCatalog(), InMemoryReservationStore(), FakeSender(fail=True))
        r = svc.reserve("Maya", "maya@example.com", "R7", d(12), d(14))
        self.assertIsInstance(r, Accepted)
        self.assertEqual(svc.get(r.reservation_id).status, "Confirmed")

    def test_9_confirmation_is_sent_once(self):
        self.book()
        self.assertEqual([m.reservation_id for m in self.sender.sent], ["R101"])


if __name__ == "__main__":
    unittest.main()
