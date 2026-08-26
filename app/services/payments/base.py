"""Payment gateway abstraction.

The rest of the system only talks to this interface, so Zarinpal can be swapped
for IDPay or manual card-to-card confirmation without touching order logic.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class PaymentRequest:
    order_id: int
    amount_toman: int
    description: str


@dataclass
class PaymentLink:
    url: str
    authority: str  # gateway-side identifier stored on the order


@dataclass
class VerificationResult:
    ok: bool
    ref_id: Optional[str] = None
    error: Optional[str] = None


class PaymentGateway(ABC):
    name: str = "abstract"

    @abstractmethod
    async def create_payment(self, request: PaymentRequest) -> PaymentLink:
        """Create a payment and return the customer-facing URL."""

    @abstractmethod
    async def verify(self, authority: str, amount_toman: int) -> VerificationResult:
        """Verify a returned payment by its authority."""


_gateway: Optional[PaymentGateway] = None


def get_gateway() -> Optional[PaymentGateway]:
    """Lazily construct the configured gateway (None if not configured)."""
    global _gateway
    if _gateway is None:
        from app.config import settings

        if settings.zarinpal_configured:
            from app.services.payments.zarinpal import ZarinpalGateway

            _gateway = ZarinpalGateway()
    return _gateway
