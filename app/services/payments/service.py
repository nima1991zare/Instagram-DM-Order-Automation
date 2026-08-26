"""Payment orchestration: link creation for an order + callback verification."""
from __future__ import annotations

from loguru import logger
from sqlalchemy import select

from app.db import db_session
from app.locales import t, tc
from app.models import Event, Order, Thread
from app.notify import notify_admins
from app.services.payments.base import PaymentRequest, get_gateway
from app.utils.persian import format_number


async def send_payment_link(order_id: int) -> str:
    """Create a payment link and DM it to the customer. Returns the URL."""
    gateway = get_gateway()
    if gateway is None:
        raise RuntimeError("payment gateway not configured")

    async with db_session() as session:
        order = await session.get(Order, order_id)
        if order is None:
            raise RuntimeError(f"order {order_id} not found")
        thread = await session.get(Thread, order.thread_id)

    link = await gateway.create_payment(PaymentRequest(
        order_id=order.id,
        amount_toman=order.total,
        description=f"Order #{order.id}",
    ))

    async with db_session() as session:
        db_order = await session.get(Order, order_id)
        db_order.payment_authority = link.authority
        session.add(Event(type="payment_link_created",
                          payload={"order_id": order_id, "gateway": gateway.name}))

    from app.instagram.sender import send_dm
    await send_dm(
        thread,
        tc("payment_link_msg", order_id=format_number(order.id), url=link.url),
        human_like=False,
        auto=True,
        intent="payment_link",
    )
    return link.url


async def handle_callback(authority: str, status: str) -> bool:
    """Zarinpal redirect callback: verify, mark paid, notify both sides."""
    gateway = get_gateway()
    if gateway is None:
        return False

    async with db_session() as session:
        order = (await session.execute(
            select(Order).where(Order.payment_authority == authority)
        )).scalar_one_or_none()
        if order is None:
            logger.warning("Payment callback for unknown authority ...{}", authority[-6:])
            return False
        order_id, total, already_paid = order.id, order.total, order.status == "paid"

    if status != "OK":
        logger.info("Payment cancelled by customer for order {}", order_id)
        return False
    if already_paid:
        return True

    result = await gateway.verify(authority, total)
    if not result.ok:
        logger.warning("Payment verify failed for order {}: {}", order_id, result.error)
        return False

    async with db_session() as session:
        session.add(Event(type="payment_verified",
                          payload={"order_id": order_id, "ref_id": result.ref_id}))

    from app.services.orders.service import set_status
    await set_status(order_id, "paid", payment_ref=result.ref_id)  # also DMs the customer
    await notify_admins(t("alert_payment_ok", order_id=order_id, ref=result.ref_id or "-"))
    return True
