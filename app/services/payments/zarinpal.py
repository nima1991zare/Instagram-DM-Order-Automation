"""Zarinpal v4 REST gateway implementation (sandbox supported)."""
from __future__ import annotations

import httpx
from loguru import logger

from app.config import settings
from app.services.payments.base import (
    PaymentGateway,
    PaymentLink,
    PaymentRequest,
    VerificationResult,
)


class ZarinpalGateway(PaymentGateway):
    name = "zarinpal"

    def __init__(self) -> None:
        host = "sandbox.zarinpal.com" if settings.zarinpal_sandbox else "payment.zarinpal.com"
        self.api_base = f"https://{host}/pg/v4/payment"
        self.start_pay = f"https://{host}/pg/StartPay"

    @property
    def callback_url(self) -> str:
        return f"{settings.callback_base_url.rstrip('/')}/payments/zarinpal/callback"

    async def create_payment(self, request: PaymentRequest) -> PaymentLink:
        payload = {
            "merchant_id": settings.zarinpal_merchant_id,
            "amount": request.amount_toman,
            "currency": "IRT",  # Toman
            "callback_url": self.callback_url,
            "description": request.description,
            "metadata": {"order_id": str(request.order_id)},
        }
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(f"{self.api_base}/request.json", json=payload)
            response.raise_for_status()
            data = response.json().get("data") or {}
        if data.get("code") != 100 or not data.get("authority"):
            errors = response.json().get("errors")
            raise RuntimeError(f"Zarinpal request failed: {errors or data}")
        authority = data["authority"]
        logger.info("Zarinpal payment created for order {} (authority ...{})",
                    request.order_id, authority[-6:])
        return PaymentLink(url=f"{self.start_pay}/{authority}", authority=authority)

    async def verify(self, authority: str, amount_toman: int) -> VerificationResult:
        payload = {
            "merchant_id": settings.zarinpal_merchant_id,
            "amount": amount_toman,
            "currency": "IRT",
            "authority": authority,
        }
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.post(f"{self.api_base}/verify.json", json=payload)
                response.raise_for_status()
                data = response.json().get("data") or {}
        except Exception as exc:  # noqa: BLE001
            return VerificationResult(ok=False, error=str(exc))
        code = data.get("code")
        if code in (100, 101):  # 101 = already verified
            return VerificationResult(ok=True, ref_id=str(data.get("ref_id", "")))
        return VerificationResult(ok=False, error=f"verify code={code}")
