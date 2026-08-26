"""Catalog-driven Persian reply builders (price / stock / shipping / greeting)."""
from __future__ import annotations

from app.locales import tc
from app.models import Product, ShopSettings
from app.services.catalog import matcher
from app.services.catalog.service import catalog_examples
from app.utils.persian import format_toman


def _ambiguous_reply(candidates: list[Product]) -> str:
    options = "\n".join(f"• {p.name} — {format_toman(p.price)}" for p in candidates)
    return tc("ambiguous_products", options=options)


async def _not_found_reply() -> str:
    return tc("product_not_found", examples=await catalog_examples())


async def price_reply(query: str, products: list[Product]) -> str:
    result = matcher.match(query, products)
    if result.status == "ambiguous":
        return _ambiguous_reply(result.candidates)
    if result.status == "none":
        return await _not_found_reply()
    p = result.product
    stock_line = tc("price_in_stock") if p.in_stock else tc("price_out_of_stock")
    return tc("price_reply", name=p.name, price=format_toman(p.price), stock=stock_line)


async def stock_reply(query: str, products: list[Product]) -> str:
    result = matcher.match(query, products)
    if result.status == "ambiguous":
        return _ambiguous_reply(result.candidates)
    if result.status == "none":
        return await _not_found_reply()
    p = result.product
    if p.in_stock:
        return tc("stock_yes", name=p.name, price=format_toman(p.price))
    return tc("stock_no", name=p.name)


def shipping_reply(cfg: ShopSettings) -> str:
    return cfg.shipping_text or tc("default_shipping")


def greeting_reply(cfg: ShopSettings) -> str:
    return cfg.greeting_text or tc("default_greeting")


def fallback_reply(cfg: ShopSettings) -> str:
    return cfg.fallback_text or tc("default_fallback")
