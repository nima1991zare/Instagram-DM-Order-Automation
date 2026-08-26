"""Deterministic keyword intent classification."""
from __future__ import annotations

from dataclasses import dataclass

from app.services.intent import keywords


@dataclass
class IntentResult:
    intent: str
    confidence: float
    source: str = "keywords"


async def detect(
    text: str,
    *,
    keyword_overrides: dict | None,
) -> IntentResult:
    intent, confidence = keywords.detect(text, keyword_overrides)
    return IntentResult(intent=intent, confidence=confidence)
