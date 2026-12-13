import time
from datetime import date

from .domain import Reservation
from .notifications import Notifier
from .stores import ReservationStore

ROOMS = ["R7", "R8"]


class BookingService:
    """Depends on two interfaces only (Dependency Inversion)."""

    def __init__(self, store: ReservationStore, notifier: Notifier, slow: float = 0.0):
        self.store, self.notifier, self.slow = store, notifier, slow

    def search(self, ci: date, co: date):
        return [r for r in ROOMS if not self.store.overlaps(r, ci, co)]

    def reserve(self, guest, email, room, ci, co):
        if co <= ci or room not in ROOMS:
            return "Invalid", None
        if self.store.overlaps(room, ci, co):
            return "Unavailable", None
        time.sleep(self.slow)
        res = Reservation(self.store.next_id(), guest, email, room, ci, co)
        self.store.add(res)
        try:                                           # R6: a failed email never loses a booking
            self.notifier.send(email, f"booking {res.id} confirmed")
        except Exception:
            pass
        return "Accepted", res.id

    def cancel(self, rid):
        r = self.store.find(rid)
        if r is None or r.status == "Cancelled":
            return False
        r.status = "Cancelled"
        return True

    def get(self, rid):
        return self.store.find(rid)
