import unittest
from datetime import date

from hotel_booking.booking import BookingService
from hotel_booking.stores import ListReservationStore

d = lambda n: date(2026, 11, n)


class FakeSender:
    def __init__(self, fail=False): self.sent, self.fail = [], fail

    def send(self, email, text):
        if self.fail:
            raise RuntimeError("down")
        self.sent.append((email, text))


class Tests(unittest.TestCase):
    def setUp(self):
        self.sender = FakeSender()
        self.s = BookingService(ListReservationStore(), self.sender)

    def test_1_search_free_rooms(self):
        self.assertEqual(self.s.search(d(12), d(14)), ["R7", "R8"])

    def test_2_book_accepted(self):
        self.assertEqual(self.s.reserve("Maya", "m@e.com", "R7", d(12), d(14)), ("Accepted", "R101"))

    def test_3_clash_refused(self):
        self.s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertEqual(self.s.reserve("Omar", "o@e.com", "R7", d(13), d(15))[0], "Unavailable")

    def test_4_checkout_day_free(self):
        self.s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertEqual(self.s.reserve("Omar", "o@e.com", "R7", d(14), d(16))[0], "Accepted")

    def test_5_cancel_frees(self):
        _, rid = self.s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertTrue(self.s.cancel(rid))
        self.assertEqual(self.s.search(d(12), d(14)), ["R7", "R8"])

    def test_6_view(self):
        _, rid = self.s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertEqual((self.s.get(rid).guest, self.s.get(rid).status), ("Maya", "Confirmed"))

    def test_7_invalid(self):
        self.assertEqual(self.s.reserve("M", "m@e.com", "R7", d(14), d(12))[0], "Invalid")

    def test_8_failed_email_keeps_booking_R6(self):
        s = BookingService(ListReservationStore(), FakeSender(fail=True))
        st, rid = s.reserve("Maya", "m@e.com", "R7", d(12), d(14))
        self.assertEqual((st, s.get(rid).status), ("Accepted", "Confirmed"))


if __name__ == "__main__":
    unittest.main()
