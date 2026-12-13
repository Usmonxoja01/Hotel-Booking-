from dataclasses import dataclass
from datetime import date


@dataclass
class Reservation:
    id: str
    guest: str
    email: str
    room: str
    check_in: date
    check_out: date
    status: str = "Confirmed"
