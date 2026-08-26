"""Order persistence, status transitions, seller notifications, customer DMs."""
from __future__ import annotations

import csv
import io

from loguru import logger
from sqlalchemy import select

from app.db import db_session
from app.locales import t, tc
from app.models import Event, Order, Thread
from app.notify import notify_admins
from app.utils.persian import format_number, format_toman

_STATUS_DM_KEYS = {
    "approved": "order_approved_dm",
    "rejected": "order_rejected_dm",
    "paid": "order_paid_dm",
    "shipped": "order_shipped_dm",
    "done": "order_done_dm",
}


def order_card_text(order: Order, thread: Thread) -> str:
    items = "\n".join(
        tc("order_item_line", name=i["name"], qty=format_number(i["qty"]),
           price=format_toman(i["price"] * i["qty"]))
        for i in order.items
    )
    customer = order.customer or {}
    return t(
        "order_card",
        id=order.id,
        status=t(f"status_{order.status}"),
        ig=thread.ig_username or "?",
        name=customer.get("name", "-"),
        phone=customer.get("phone", "-"),
        address=customer.get("address", "-"),
        items=items,
        total=format_toman(order.total),
        date=order.created_at.strftime("%Y-%m-%d %H:%M"),
    )


async def create_order(thread: Thread, payload: dict) -> Order:
    async with db_session() as session:
        order = Order(
            thread_id=thread.id,
            items=payload["items"],
            total=payload["total"],
            customer={**payload["customer"], "ig_username": thread.ig_username},
            status="new",
        )
        session.add(order)
        await session.flush()
        session.add(Event(type="order_created",
                          payload={"order_id": order.id, "total": order.total}))
        order_id = order.id

    async with db_session() as session:
        order = await session.get(Order, order_id)

    # seller card with action buttons (lazy import avoids circular dependency)
    try:
        from app.telegram.keyboards import order_actions_kb
        await notify_admins(
            t("alert_new_order") + "\n\n" + order_card_text(order, thread),
            reply_markup=order_actions_kb(order),
        )
    except Exception as exc:  # noqa: BLE001 — Telegram down must not lose the order
        logger.error("Order card notification failed: {}", exc)
    return order


async def set_status(order_id: int, status: str, payment_ref: str | None = None) -> Order | None:
    """Update status, audit it, and DM the customer an update (queued if limited)."""
    async with db_session() as session:
        order = await session.get(Order, order_id)
        if order is None:
            return None
        order.status = status
        if payment_ref:
            order.payment_ref = payment_ref
        session.add(Event(type="order_status",
                          payload={"order_id": order_id, "status": status}))
        thread = await session.get(Thread, order.thread_id)

    dm_key = _STATUS_DM_KEYS.get(status)
    if dm_key and thread is not None:
        text = tc(dm_key, order_id=format_number(order_id), ref=payment_ref or "-")
        try:
            from app.instagram.sender import send_dm
            await send_dm(thread, text, human_like=False, auto=True, intent="status_update")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Customer status DM failed for order {}: {}", order_id, exc)
    return order


async def export_csv() -> bytes:
    async with db_session() as session:
        orders = list((await session.execute(select(Order).order_by(Order.id))).scalars())
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "status", "total_toman", "customer_name", "phone", "address",
                     "ig_username", "items", "payment_ref", "created_at"])
    for o in orders:
        c = o.customer or {}
        items = "; ".join(f"{i['name']} x{i['qty']}" for i in o.items)
        writer.writerow([o.id, o.status, o.total, c.get("name", ""), c.get("phone", ""),
                         c.get("address", ""), c.get("ig_username", ""), items,
                         o.payment_ref or "", o.created_at.isoformat()])
    return buf.getvalue().encode("utf-8-sig")  # BOM => Excel opens Persian correctly
