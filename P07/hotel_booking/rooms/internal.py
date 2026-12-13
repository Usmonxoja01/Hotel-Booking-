"""Rooms context: internal code. Only the wiring (main.py) and the tests may import this file."""
from ..db import connect
from .catalog import Room

DEFAULT_ROOMS = [Room("R7", "standard", 90), Room("R8", "deluxe", 140)]


class InMemoryRoomCatalog:
    def __init__(self, rooms: list[Room] | None = None):
        self._rooms = list(rooms if rooms is not None else DEFAULT_ROOMS)

    def all_rooms(self) -> list[Room]:
        return list(self._rooms)

    def get(self, room_id: str) -> Room | None:
        return next((r for r in self._rooms if r.id == room_id), None)


class PostgresRoomCatalog:
    """Reads the rooms table created by db/init.sql."""

    def __init__(self, dsn: str):
        self._dsn = dsn

    def all_rooms(self) -> list[Room]:
        with connect(self._dsn) as c:
            rows = c.execute("SELECT id, kind, price_per_night FROM rooms ORDER BY id").fetchall()
        return [Room(*r) for r in rows]

    def get(self, room_id: str) -> Room | None:
        with connect(self._dsn) as c:
            row = c.execute("SELECT id, kind, price_per_night FROM rooms WHERE id = %s", (room_id,)).fetchone()
        return Room(*row) if row else None
