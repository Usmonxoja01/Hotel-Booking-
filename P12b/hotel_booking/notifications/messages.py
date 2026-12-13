"""Notifications context: public contract (messages and interfaces)."""
from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True)
class Confirmation:
    """What Notifications needs to tell a guest. Plain strings: no dependency on Reservations (P06)."""
    reservation_id: str
    guest_name: str
    guest_email: str
    room: str
    check_in: str
    check_out: str

    @property
    def message_id(self) -> str:
        return f"confirm-{self.reservation_id}"

    def body(self) -> str:
        return (f"Dear {self.guest_name}, your booking {self.reservation_id} is confirmed: "
                f"room {self.room}, {self.check_in} to {self.check_out}.")

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Confirmation":
        return Confirmation(**d)


class Notifier(Protocol):
    def send(self, message: Confirmation) -> None: ...


class OutboxSource(Protocol):
    """Whoever keeps the outbox table (the reservation store) offers these two methods."""
    def fetch_unpublished(self, limit: int = 100) -> list[tuple[int, dict]]: ...
    def mark_published(self, outbox_id: int) -> None: ...


class Broker(Protocol):
    def publish(self, stream: str, payload: dict) -> str: ...
    def read(self, stream: str, group: str, consumer: str, count: int = 10, block_ms: int = 0) -> list[tuple[str, dict]]: ...
    def ack(self, stream: str, group: str, message_id: str) -> None: ...


class EmailLog(Protocol):
    def record_if_new(self, message_id: str, to_addr: str, body: str) -> bool: ...
