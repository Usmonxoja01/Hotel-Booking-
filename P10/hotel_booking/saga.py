"""P12c: a booking with a deposit is three commits on two systems: hold, charge, confirm.
There is no global rollback with a card company, so every step has a way to be undone (compensation)."""
import os
from dataclasses import dataclass

from .payments import PaymentDeclined, RefundRefused, deposit_for
from .reservations import Accepted, BookingService


@dataclass(frozen=True)
class PaymentFailed:
    reason: str


class SimulatedCrash(Exception):
    pass


def hard_exit():
    os._exit(137)                              # the real thing: the process just disappears


class Saga:
    def __init__(self, booking: BookingService, gateway, *, hold_seconds: float = 900,
                 crash_at: str | None = None, on_crash=hard_exit):
        self.booking, self.gateway = booking, gateway
        self.hold_seconds, self.crash_at, self.on_crash = hold_seconds, crash_at, on_crash

    def _maybe_crash(self, where: str):
        if self.crash_at == where:
            self.on_crash()

    def book(self, name, email, room, check_in, check_out, idem=None):
        result = self.booking.reserve(name, email, room, check_in, check_out, idem=idem,
                                      status="Pending", saga_state="Held")           # step 1: hold the room
        if not isinstance(result, Accepted) or result.replayed:
            return result
        return self._forward(result.reservation_id, email, deposit_for((check_out - check_in).days))

    def _forward(self, rid: str, email: str, amount: int):
        try:
            ref = self.gateway.charge(rid, amount, email)                              # step 2: charge (idempotent per rid)
        except PaymentDeclined as e:
            self.booking.release_held(rid, "Declined")                                 # compensation: let the room go
            return PaymentFailed(str(e))
        self._maybe_crash("after-charge")
        self.booking.mark_charged(rid, ref)
        if self.booking.confirm_held(rid):                                             # step 3: confirm
            return Accepted(rid, "Confirmed")
        self._compensate_payment(rid, ref)                                             # confirm refused -> money back
        return PaymentFailed("the room could no longer be held; the deposit is being refunded")

    def _compensate_payment(self, rid: str, ref: str | None):
        if not ref:
            return
        try:
            self.gateway.refund(ref)
        except RefundRefused as e:
            self.booking.mark_needs_human(rid, f"{e}; payment {ref} must be refunded by hand")

    def recover(self) -> dict:
        """Run at start. Every saga that did not finish is either completed or compensated."""
        out = {"completed": [], "compensated": [], "needs_human": []}
        for run in self.booking.open_sagas():
            rid = run["reservation_id"]
            res = self.booking.get(rid)
            if res is None:
                continue
            if run["age_seconds"] > self.hold_seconds:                                 # the hold ran out
                self.booking.release_held(rid, "Expired")
                ref = run["payment_ref"] or self.gateway.lookup(rid)
                self._compensate_payment(rid, ref)
                intray = [i for i in self._intray() if i["reservation_id"] == rid]
                (out["needs_human"] if intray else out["compensated"]).append(rid)
            else:
                r = self._forward(rid, res.guest_email, deposit_for(res.nights()))
                if isinstance(r, Accepted):
                    out["completed"].append(rid)
                else:
                    out["compensated"].append(rid)
        return out

    def _intray(self):
        return self.booking.store.intray()
