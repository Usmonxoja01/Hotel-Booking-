"""Reservations context: domain objects and results."""
from dataclasses import dataclass, field
from datetime import date


@dataclass
class Reservation:
    id: str
    guest_name: str
    guest_email: str
    room: str
    check_in: date
    check_out: date
    status: str = "Confirmed"            # Pending | Confirmed | Cancelled
    special_request: str = ""
    special_vector: dict = field(default_factory=dict)

    def nights(self) -> int:
        return (self.check_out - self.check_in).days


@dataclass(frozen=True)
class Accepted:
    reservation_id: str
    status: str = "Confirmed"
    replayed: bool = False               # True when an Idempotency-Key retry got the first answer again


@dataclass(frozen=True)
class Unavailable:
    reason: str = "room is not free for these nights"


@dataclass(frozen=True)
class Invalid:
    reason: str


@dataclass(frozen=True)
class KeyConflict:
    reason: str = "this Idempotency-Key was already used for a different booking"


class OverlapRejected(Exception):
    """The store refused a save because the room is already booked (P09)."""


class KeyReused(Exception):
    """The Idempotency-Key exists with a different request hash (P11)."""
