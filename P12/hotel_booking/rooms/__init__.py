"""Rooms: public contract. Other modules import only from here, never from internal."""
from .catalog import Room, RoomCatalog

__all__ = ["Room", "RoomCatalog"]
