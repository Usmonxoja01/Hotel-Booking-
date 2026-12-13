"""Reservations context: the booking rule. Knows only interfaces, never a concrete store or sender."""
import logging
import time
from datetime import date
from typing import Protocol

from ..notifications import Confirmation, Notifier
from ..rooms import Room, RoomCatalog
from .domain import (Accepted, Invalid, KeyConflict, KeyReused, OverlapRejected, Reservation, Unavailable)
from .vector import CONCURRENT, EQUAL, NEWER, OLDER, compare, merge

log = logging.getLogger("booking")


class ReservationStore(Protocol):
    def next_id(self) -> str: ...
    def save(self, res: Reservation, idem=None, note=None, saga_state=None) -> tuple[Reservation, bool]: ...
    def find_by_key(self, key: str) -> tuple[str, str] | None: ...
    def get(self, rid: str) -> Reservation | None: ...
    def cancel(self, rid: str) -> bool: ...
    def booked_rooms(self, check_in: date, check_out: date) -> set[str]: ...


class BookingService:
    def __init__(self, catalog: RoomCatalog, store: ReservationStore, notifier: Notifier | None = None,
                 *, use_outbox: bool = False, slow_step: float = 0.0):
        self.catalog, self.store, self.notifier = catalog, store, notifier
        self.use_outbox = use_outbox          # P12c: write the note in the booking's own transaction
        self.slow_step = slow_step            # P09: widens the gap between "check" and "save" for the race

    # ---------- search ----------
    def search(self, check_in: date, check_out: date) -> list[Room]:
        if check_out <= check_in:
            return []
        taken = self.store.booked_rooms(check_in, check_out)
        return [r for r in self.catalog.all_rooms() if r.id not in taken]

    # ---------- book ----------
    def _validate(self, name, email, room_id, check_in, check_out) -> str | None:
        if not name or not name.strip():
            return "guest name is required"
        if "@" not in (email or ""):
            return "guest email is not valid"
        if check_out <= check_in:
            return "check-out must be after check-in"
        if self.catalog.get(room_id) is None:
            return f"unknown room {room_id}"
        return None

    def reserve(self, guest_name, guest_email, room_id, check_in: date, check_out: date, *,
                idem: tuple[str, str] | None = None, status: str = "Confirmed",
                saga_state: str | None = None, special_request: str = ""):
        problem = self._validate(guest_name, guest_email, room_id, check_in, check_out)
        if problem:
            return Invalid(problem)
        if idem:                                           # P11: a retry gets the first answer back
            found = self.store.find_by_key(idem[0])
            if found:
                rid, stored_hash = found
                if stored_hash != idem[1]:
                    return KeyConflict()
                return Accepted(rid, self.store.get(rid).status, replayed=True)
        if room_id in self.store.booked_rooms(check_in, check_out):          # 1. check
            return Unavailable()
        if self.slow_step:
            time.sleep(self.slow_step)
        res = Reservation(self.store.next_id(), guest_name.strip(), guest_email.strip(), room_id,
                          check_in, check_out, status, special_request)
        note = None
        if self.use_outbox and status == "Confirmed":
            note = self._confirmation(res).to_dict()
        try:
            saved, replayed = self.store.save(res, idem, note, saga_state)   # 2. save (the store has the last word)
        except OverlapRejected:
            return Unavailable()
        except KeyReused:
            return KeyConflict()
        if replayed:
            return Accepted(saved.id, saved.status, replayed=True)
        if not self.use_outbox and status == "Confirmed":
            self._notify(saved)
        return Accepted(saved.id, saved.status)

    @staticmethod
    def _confirmation(res: Reservation) -> Confirmation:
        return Confirmation(res.id, res.guest_name, res.guest_email, res.room,
                            res.check_in.isoformat(), res.check_out.isoformat())

    def _notify(self, res: Reservation) -> None:
        """R6: a failed email never loses a booking."""
        if self.notifier is None:
            return
        try:
            self.notifier.send(self._confirmation(res))
        except Exception:
            log.exception("confirmation for %s could not be sent; the booking stays", res.id)

    # ---------- cancel / view ----------
    def cancel(self, rid: str) -> bool:
        return self.store.cancel(rid)

    def get(self, rid: str) -> Reservation | None:
        return self.store.get(rid)

    # ---------- saga steps (used by the saga in saga.py) ----------
    def confirm_held(self, rid: str) -> bool:
        res = self.store.get(rid)
        if res is None:
            return False
        note = self._confirmation(res).to_dict() if self.use_outbox else None
        ok = self.store.confirm(rid, note)
        if ok and not self.use_outbox:
            self._notify(self.store.get(rid))
        return ok

    def release_held(self, rid: str, state: str = "Declined") -> bool:
        return self.store.release(rid, state)

    def mark_charged(self, rid: str, payment_ref: str) -> None:
        self.store.set_saga_state(rid, "Charged", payment_ref)

    def open_sagas(self) -> list[dict]:
        return self.store.open_sagas()

    def mark_needs_human(self, rid: str, detail: str) -> None:
        self.store.set_saga_state(rid, "NeedsHuman")
        self.store.add_intray("refund-refused", rid, detail)

    # ---------- P12c: special request edits with a version vector ----------
    def edit_special_request(self, rid: str, text: str, vector: dict) -> tuple[str, Reservation | None]:
        """Returns ('accepted' | 'refused' | 'clash' | 'not-found', reservation)."""
        res = self.store.get(rid)
        if res is None:
            return "not-found", None
        how = compare(vector, res.special_vector)
        if how == NEWER:
            self.store.set_special_request(rid, text, vector)
            return "accepted", self.store.get(rid)
        if how in (OLDER, EQUAL):
            return "refused", res                      # an out-of-date edit must not overwrite
        # CONCURRENT: two machines edited at the same moment. Keep both, let the front desk decide.
        self.store.add_clash(rid, res.special_request, res.special_vector, text, vector)
        self.store.set_special_request(rid, res.special_request, merge(vector, res.special_vector))
        return "clash", self.store.get(rid)
