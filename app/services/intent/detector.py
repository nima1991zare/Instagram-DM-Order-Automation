"""Intent orchestrator: automation when enabled & configured, keyword fallback always.

Returned meta may include 'product' and 'quantity' hints from the automation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from app.config import settings
from app.services.intent import automation, keywords


@dataclass
class IntentResult:
    intent: str
    confidence: float
    product_hint: Optional[str] = None
    quantity_hint: Optional[int] = None
    source: str = "keywords"
    extras: dict = field(default_factory=dict)


async def detect(
    text: str,
    *,
    ai_enabled: bool,
    keyword_overrides: dict | None,
    catalog_lines: list[str],
) -> IntentResult:
    if ai_enabled and settings.ai_configured:
        result = await automation.classify(text, catalog_lines)
        if result is not None:
            return IntentResult(
                intent=result["intent"],
                confidence=result["confidence"],
                product_hint=result.get("product"),
                quantity_hint=result.get("quantity"),
                source="automation",
            )
    intent, confidence = keywords.detect(text, keyword_overrides)
    return IntentResult(intent=intent, confidence=confidence, source="keywords")
