"""Payments context: internal code. A simulated card company (another company's system)."""
import json
import os
import threading

from .gateway import PaymentDeclined, RefundRefused


class SimulatedCardCompany:
    """Keeps its own books, outside the hotel's databases. If `path` is given the books survive a crash
    of the hotel app (like a real card company would)."""

    def __init__(self, path: str | None = None, decline_emails=(), refuse_refunds: bool = False):
        self._path = path
        self._lock = threading.Lock()
        self.decline_emails = set(decline_emails)
        self.refuse_refunds = refuse_refunds
        self._books = {"charges": {}, "refunded": []}
        if path and os.path.exists(path):
            with open(path) as f:
                self._books = json.load(f)

    def _save(self):
        if self._path:
            tmp = self._path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self._books, f)
            os.replace(tmp, self._path)

    def charge(self, reference, amount_eur, guest_email):
        with self._lock:
            if reference in self._books["charges"]:
                return self._books["charges"][reference]["ref"]
            if guest_email in self.decline_emails:
                raise PaymentDeclined(f"card declined for {guest_email}")
            ref = f"pay-{reference}"
            self._books["charges"][reference] = {"ref": ref, "amount": amount_eur}
            self._save()
            return ref

    def refund(self, payment_ref):
        with self._lock:
            if self.refuse_refunds:
                raise RefundRefused(f"card company refused to refund {payment_ref}")
            if payment_ref not in self._books["refunded"]:
                self._books["refunded"].append(payment_ref)
                self._save()

    def lookup(self, reference):
        with self._lock:
            c = self._books["charges"].get(reference)
            return c["ref"] if c else None

    def is_refunded(self, payment_ref) -> bool:
        return payment_ref in self._books["refunded"]
