"""Per-thread order capture state machine.

Steps: product -> qty -> name -> phone -> address -> confirm
State lives in threads.order_state (JSON) so flows survive restarts and can be
resumed gracefully. Customer can cancel at any step.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.locales import tc
from app.models import Product
from app.services.catalog import matcher
from app.utils.persian import (
    format_number,
    format_toman,
    normalize,
    parse_phone,
    parse_quantity,
)

CANCEL_WORDS = {"انصراف", "لغو", "بیخیال", "بی خیال", "کنسل", "cancel", "laghv", "enseraf"}
CONFIRM_WORDS = {"تایید", "تائید", "بله", "اره", "آره", "اوکی", "باشه", "درسته", "ok",
                 "okay", "confirm", "tayid", "taeed", "bale", "are"}


@dataclass
class StepResult:
    reply: str
    state: Optional[dict]          # new order_state (None = flow finished/cancelled)
    completed: bool = False        # True => caller must persist the order
    order_payload: Optional[dict] = None  # {items, customer, total}


def _is_cancel(text: str) -> bool:
    norm = normalize(text)
    return any(w in norm for w in (normalize(w) for w in CANCEL_WORDS))


def _is_confirm(text: str) -> bool:
    norm = normalize(text)
    return any(re.search(rf"(?<!\S){re.escape(normalize(w))}(?!\S)", norm)
               for w in CONFIRM_WORDS)


def _items_summary(items: list[dict]) -> str:
    return "\n".join(
        tc("order_item_line", name=i["name"], qty=format_number(i["qty"]),
           price=format_toman(i["price"] * i["qty"]))
        for i in items
    )


def _total(items: list[dict]) -> int:
    return sum(i["price"] * i["qty"] for i in items)


def _confirm_message(state: dict) -> str:
    customer = state["customer"]
    return tc(
        "order_confirm",
        items=_items_summary(state["items"]),
        total=format_toman(_total(state["items"])),
        name=customer["name"],
        phone=customer["phone"],
        address=customer["address"],
    )


def start(product: Optional[Product] = None, qty: Optional[int] = None) -> StepResult:
    """Begin a new order flow, optionally pre-filled from intent hints."""
    state: dict = {"step": "product", "items": [], "customer": {}}
    if product is None:
        return StepResult(reply=tc("order_ask_product"), state=state)
    if not product.in_stock:
        return StepResult(reply=tc("order_out_of_stock", name=product.name), state=state)
    state["pending_product"] = {"product_id": product.id, "name": product.name,
                                "price": product.price}
    if qty:
        state["items"] = [{**state.pop("pending_product"), "qty": qty}]
        state["step"] = "name"
        return StepResult(reply=tc("order_ask_name"), state=state)
    state["step"] = "qty"
    return StepResult(reply=tc("order_ask_qty", name=product.name), state=state)


def advance(state: dict, text: str, products: list[Product]) -> StepResult:
    """Feed one customer message into an active flow."""
    if _is_cancel(text):
        return StepResult(reply=tc("order_cancelled"), state=None)

    step = state.get("step", "product")

    if step == "product":
        result = matcher.match(text, products)
        if result.status == "none":
            return StepResult(reply=tc("order_ask_product"), state=state)
        if result.status == "ambiguous":
            options = "\n".join(f"• {p.name} — {format_toman(p.price)}"
                                for p in result.candidates)
            return StepResult(reply=tc("ambiguous_products", options=options), state=state)
        product = result.product
        if not product.in_stock:
            return StepResult(reply=tc("order_out_of_stock", name=product.name), state=state)
        state["pending_product"] = {"product_id": product.id, "name": product.name,
                                    "price": product.price}
        qty = parse_quantity(text)
        if qty:
            state["items"].append({**state.pop("pending_product"), "qty": qty})
            state["step"] = "name"
            return StepResult(reply=tc("order_ask_name"), state=state)
        state["step"] = "qty"
        return StepResult(reply=tc("order_ask_qty", name=product.name), state=state)

    if step == "qty":
        qty = parse_quantity(text)
        if not qty:
            return StepResult(reply=tc("order_invalid_qty"), state=state)
        pending = state.pop("pending_product", None)
        if pending is None:
            state["step"] = "product"
            return StepResult(reply=tc("order_ask_product"), state=state)
        state["items"].append({**pending, "qty": qty})
        state["step"] = "name"
        return StepResult(reply=tc("order_ask_name"), state=state)

    if step == "name":
        name = text.strip()
        if len(name) < 3:
            return StepResult(reply=tc("order_invalid_name"), state=state)
        state["customer"]["name"] = name[:120]
        state["step"] = "phone"
        return StepResult(reply=tc("order_ask_phone"), state=state)

    if step == "phone":
        phone = parse_phone(text)
        if not phone:
            return StepResult(reply=tc("order_invalid_phone"), state=state)
        state["customer"]["phone"] = phone
        state["step"] = "address"
        return StepResult(reply=tc("order_ask_address"), state=state)

    if step == "address":
        address = text.strip()
        if len(address) < 10:
            return StepResult(reply=tc("order_invalid_address"), state=state)
        state["customer"]["address"] = address[:600]
        state["step"] = "confirm"
        return StepResult(reply=_confirm_message(state), state=state)

    if step == "confirm":
        if _is_confirm(text):
            payload = {
                "items": state["items"],
                "customer": state["customer"],
                "total": _total(state["items"]),
            }
            return StepResult(reply="", state=None, completed=True, order_payload=payload)
        return StepResult(reply=tc("order_confirm_hint"), state=state)

    # unknown step (corrupt state) -> restart gracefully
    return StepResult(reply=tc("order_ask_product"),
                      state={"step": "product", "items": [], "customer": {}})
