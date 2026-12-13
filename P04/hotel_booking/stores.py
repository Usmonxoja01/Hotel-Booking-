from typing import Protocol

from .domain import Reservation


class ReservationStore(Protocol):
    def add(self, res: Reservation) -> None: ...
    def find(self, rid: str) -> Reservation | None: ...
    def overlaps(self, room, ci, co) -> bool: ...
    def next_id(self) -> str: ...


class ListReservationStore:
    def __init__(self):
        self.items, self._n = [], 101

    def add(self, res): self.items.append(res)
    def find(self, rid): return next((r for r in self.items if r.id == rid), None)

    def overlaps(self, room, ci, co):
        return any(r.room == room and r.status != "Cancelled" and r.check_in < co and ci < r.check_out for r in self.items)

    def next_id(self):
        n, self._n = self._n, self._n + 1
        return f"R{n}"
