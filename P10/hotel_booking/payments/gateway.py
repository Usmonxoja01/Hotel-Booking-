"""Payments context: public contract."""
from typing import Protocol

DEPOSIT_PER_NIGHT_EUR = 120


def deposit_for(nights: int) -> int:
    return DEPOSIT_PER_NIGHT_EUR * nights


class PaymentDeclined(Exception):
    """The card company said no."""


class RefundRefused(Exception):
    """The card company will not take the money back (the charge cannot be undone by us)."""


class PaymentGateway(Protocol):
    def charge(self, reference: str, amount_eur: int, guest_email: str) -> str:
        """Charge once per reference (calling again returns the same payment ref). Raises PaymentDeclined."""

    def refund(self, payment_ref: str) -> None:
        """Raises RefundRefused."""

    def lookup(self, reference: str) -> str | None:
        """The payment ref for a reference, or None if there was no charge."""
