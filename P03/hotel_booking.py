"""P03: hotel booking app, version 1. Reservations are kept in memory.
   python hotel_booking.py          the nine demo lines
   python hotel_booking.py --race   two guests, one room at the same moment"""
import sys
import threading
import time
from dataclasses import dataclass
from datetime import date


@dataclass
class Reservation:
    id: str
    guest: str
    room: str
    check_in: date
    check_out: date
    status: str = "Confirmed"


class ReservationStore:
    def __init__(self):
        self.items: list[Reservation] = []
        self.next = 101

    def overlaps(self, room, ci, co):
        return any(r.room == room and r.status != "Cancelled" and r.check_in < co and ci < r.check_out for r in self.items)


class EmailSender:
    def send(self, guest, text):
        print(f"   (email to {guest}: {text})")


class BookingService:
    ROOMS = ["R7", "R8"]

    def __init__(self, slow=0.0):
        self.store, self.sender, self.slow = ReservationStore(), EmailSender(), slow

    def search(self, ci, co):
        return [r for r in self.ROOMS if not self.store.overlaps(r, ci, co)]

    def reserve(self, guest, room, ci, co):
        if self.store.overlaps(room, ci, co):          # 1. check
            return "Unavailable", None
        time.sleep(self.slow)                          # (the gap between check and save)
        res = Reservation(f"R{self.store.next}", guest, room, ci, co)   # 2. save
        self.store.next += 1
        self.store.items.append(res)
        self.sender.send(guest, f"booking {res.id} confirmed")
        return "Accepted", res.id

    def cancel(self, rid):
        for r in self.store.items:
            if r.id == rid and r.status != "Cancelled":
                r.status = "Cancelled"
                return True
        return False

    def get(self, rid):
        return next((r for r in self.store.items if r.id == rid), None)


def d(n):
    return date(2026, 11, n)


def demo():
    s = BookingService()
    free = lambda a, b: ", ".join(s.search(d(a), d(b))) or "none"
    print("1. Free rooms 12-14 Nov:", free(12, 14))
    st, rid = s.reserve("Maya", "R7", d(12), d(14))
    print(f"2. Maya books R7 12-14 Nov: {st}, id {rid}")
    print("3. Omar asks R7 13-15 Nov:", s.reserve("Omar", "R7", d(13), d(15))[0])
    print("4. Free rooms 12-14 Nov:", free(12, 14))
    r = s.get(rid); print(f"5. View {r.id}: {r.guest}, {r.room}, 12-14 Nov, {r.status}")
    print(f"6. Maya cancels {rid}:", "Cancelled" if s.cancel(rid) else "Not found")
    print("7. Free rooms 12-14 Nov:", free(12, 14))
    st, rid2 = s.reserve("Omar", "R7", d(13), d(15))
    print(f"8. Omar asks R7 13-15 Nov again: {st}, id {rid2}")
    r = s.get(rid2); print(f"9. View {r.id}: {r.guest}, {r.room}, 13-15 Nov, {r.status}")


def race():
    s, out = BookingService(slow=0.2), []
    ts = [threading.Thread(target=lambda g=g, a=a, b=b: out.append(s.reserve(g, "R7", d(a), d(b))))
          for g, a, b in (("Maya", 12, 14), ("Omar", 13, 15))]
    [t.start() for t in ts]; [t.join() for t in ts]
    print("Double booking!" if sum(x[0] == "Accepted" for x in out) > 1 else "OK")


if __name__ == "__main__":
    race() if "--race" in sys.argv else demo()
