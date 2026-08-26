"""Fuzzy product matching over names + aliases, Persian-normalized.

Ambiguity rule: if several products score close to the best score, we do not
guess — the caller asks the customer to pick from a short list.
"""
from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from app.models import Product
from app.utils.persian import normalize

MATCH_THRESHOLD = 72       # below this: no match
AMBIGUITY_MARGIN = 8       # runner-ups within this margin of best => ambiguous
MAX_SUGGESTIONS = 3


@dataclass
class MatchResult:
    status: str                     # "match" | "ambiguous" | "none"
    product: Product | None = None
    candidates: list[Product] | None = None


def _score(query_norm: str, product: Product) -> float:
    best = 0.0
    for name in product.all_names():
        name_norm = normalize(str(name))
        if not name_norm:
            continue
        if name_norm in query_norm or query_norm in name_norm:
            best = max(best, 100.0 if name_norm == query_norm else 92.0)
            continue
        best = max(
            best,
            fuzz.token_set_ratio(query_norm, name_norm),
            fuzz.partial_ratio(query_norm, name_norm),
        )
    return best


def match(query: str, products: list[Product]) -> MatchResult:
    query_norm = normalize(query)
    if not query_norm or not products:
        return MatchResult(status="none")

    scored = sorted(
        ((_score(query_norm, p), p) for p in products),
        key=lambda pair: pair[0],
        reverse=True,
    )
    best_score, best_product = scored[0]
    if best_score < MATCH_THRESHOLD:
        return MatchResult(status="none")

    close = [p for s, p in scored if s >= best_score - AMBIGUITY_MARGIN and s >= MATCH_THRESHOLD]
    if len(close) > 1:
        return MatchResult(status="ambiguous", candidates=close[:MAX_SUGGESTIONS])
    return MatchResult(status="match", product=best_product)
