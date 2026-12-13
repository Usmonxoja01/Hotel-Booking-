import unittest

from hotel_booking.reservations.vector import CONCURRENT, EQUAL, NEWER, OLDER, compare, merge
from hotel_booking.retry import RetryGaveUp, retry


class VectorTests(unittest.TestCase):
    def test_compare(self):
        self.assertEqual(compare({"a": 2}, {"a": 1}), NEWER)
        self.assertEqual(compare({"a": 1}, {"a": 2}), OLDER)
        self.assertEqual(compare({"a": 1}, {"a": 1}), EQUAL)
        self.assertEqual(compare({"a": 1}, {"b": 1}), CONCURRENT)
        self.assertEqual(compare({"a": 1, "b": 1}, {"a": 1}), NEWER)

    def test_merge(self):
        self.assertEqual(merge({"a": 2}, {"a": 1, "b": 3}), {"a": 2, "b": 3})


class RetryTests(unittest.TestCase):
    def test_succeeds_after_failures_with_jittered_waits(self):
        waits, calls = [], [0]
        def flaky():
            calls[0] += 1
            if calls[0] < 4:
                raise ConnectionError()
            return "ok"
        self.assertEqual(retry(flaky, sleep=waits.append, rand=lambda: 1.0, base=0.1, cap=2.0), "ok")
        self.assertEqual([round(w, 2) for w in waits], [0.1, 0.2, 0.4])       # exponential, capped, times the jitter

    def test_jitter_is_a_random_fraction_of_the_cap(self):
        waits = []
        with self.assertRaises(RetryGaveUp):
            retry(lambda: 1 / 0, retry_on=(ZeroDivisionError,), sleep=waits.append, rand=lambda: 0.5,
                  base=1.0, cap=4.0, attempts=5, deadline=1000)
        self.assertEqual(waits, [0.5, 1.0, 2.0, 2.0])

    def test_it_always_stops(self):
        t = [0.0]
        def sleep(s): t[0] += s
        calls = [0]
        def always():
            calls[0] += 1
            raise ConnectionError()
        with self.assertRaises(RetryGaveUp):
            retry(always, sleep=sleep, rand=lambda: 1.0, clock=lambda: t[0], base=1.0, cap=8.0, attempts=100, deadline=5.0)
        self.assertLess(calls[0], 100)
        self.assertLessEqual(t[0], 5.0)


if __name__ == "__main__":
    unittest.main()
