import sys
import threading
from datetime import date

from hotel_booking.booking import BookingService
from hotel_booking.notifications import EmailSender
from hotel_booking.stores import ListReservationStore

d = lambda n: date(2026, 11, n)


def demo():
    s = BookingService(ListReservationStore(), EmailSender())
    free = lambda a, b: ", ".join(s.search(d(a), d(b))) or "none"
    print("1. Free rooms 12-14 Nov:", free(12, 14))
    st, rid = s.reserve("Maya", "maya@example.com", "R7", d(12), d(14))
    print(f"2. Maya books R7 12-14 Nov: {st}, id {rid}")
    print("3. Omar asks R7 13-15 Nov:", s.reserve("Omar", "omar@example.com", "R7", d(13), d(15))[0])
    print("4. Free rooms 12-14 Nov:", free(12, 14))
    r = s.get(rid); print(f"5. View {r.id}: {r.guest}, {r.room}, 12-14 Nov, {r.status}")
    print(f"6. Maya cancels {rid}:", "Cancelled" if s.cancel(rid) else "Not found")
    print("7. Free rooms 12-14 Nov:", free(12, 14))
    st, rid2 = s.reserve("Omar", "omar@example.com", "R7", d(13), d(15))
    print(f"8. Omar asks R7 13-15 Nov again: {st}, id {rid2}")
    r = s.get(rid2); print(f"9. View {r.id}: {r.guest}, {r.room}, 13-15 Nov, {r.status}")


def race():
    s, out = BookingService(ListReservationStore(), EmailSender(), slow=0.2), []
    ts = [threading.Thread(target=lambda g=g, a=a, b=b: out.append(s.reserve(g, f"{g}@e.com", "R7", d(a), d(b))))
          for g, a, b in (("Maya", 12, 14), ("Omar", 13, 15))]
    [t.start() for t in ts]; [t.join() for t in ts]
    print("Double booking!" if sum(x[0] == "Accepted" for x in out) > 1 else "OK")   # still there in P04: P09 fixes it


if __name__ == "__main__":
    race() if "--race" in sys.argv else demo()
