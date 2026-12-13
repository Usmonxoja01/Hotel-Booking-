"""Rooms context: public contract."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Room:
    id: str
    kind: str
    price_per_night: int


class RoomCatalog(Protocol):
    def all_rooms(self) -> list[Room]: ...
    def get(self, room_id: str) -> Room | None: ...
