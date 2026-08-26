"""The message-handling pipeline (steps 3-5 of the spec).

Given a new inbound customer message:
  intent detection (automation or keyword fallback)
  -> order state machine takes precedence when a flow is active
  -> catalog / shipping / greeting replies
  -> human handoff on explicit request or low confidence (<0.6)
Every auto-reply is stored in `messages` and therefore visible from Telegram.
"""
from __future__ import annotations

from loguru import logger

from app.db import db_session
from app.locales import t, tc
from app.models import Message, ShopSettings, Thread
from app.notify import notify_admins
from app.services import replies
from app.services.catalog import matcher
from app.services.catalog.service import all_products, catalog_context_lines
from app.services.intent.detector import detect
from app.services.orders import state_machine
from app.services.orders.service import create_order
from app.utils.persian import format_number

CONFIDENCE_THRESHOLD = 0.6


async def _send(thread: Thread, text: str, intent: str | None) -> None:
    from app.instagram.client import IGPausedError
    from app.instagram.sender import send_dm

    if not text:
        return
    try:
        await send_dm(thread, text, human_like=True, auto=True, intent=intent)
    except IGPausedError:
        logger.warning("Reply dropped (paused) for thread {}", thread.ig_thread_id)


async def _handoff(thread: Thread, cfg: ShopSettings, customer_text: str) -> None:
    """Flag for human: send the 'boss will reply soon' message ONCE, silence the
    bot on this thread, alert the seller."""
    async with db_session() as session:
        db_thread = await session.get(Thread, thread.id)
        first_time = not db_thread.human_notified
        db_thread.human_notified = True
        db_thread.state = "human"

    if first_time:
        await _send(thread, replies.fallback_reply(cfg), "human_handoff")
    await notify_admins(t(
        "alert_human_needed",
        username=thread.ig_username or "?",
        text=customer_text[:400],
    ))


async def handle_unparseable(thread: Thread) -> None:
    """Non-text-only message burst (voice/photo/share) — never guess."""
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
    await _handoff(thread, cfg, "[پیام غیرمتنی / non-text message]")


async def _run_order_flow(thread: Thread, result: state_machine.StepResult) -> None:
    async with db_session() as session:
        db_thread = await session.get(Thread, thread.id)
        db_thread.order_state = result.state

    if result.completed and result.order_payload:
        order = await create_order(thread, result.order_payload)
        await _send(thread, tc("order_confirmed", order_id=format_number(order.id)),
                    "order_confirmed")
        return
    await _send(thread, result.reply, "order_flow")


async def handle_incoming(thread: Thread, text: str, message_row_id: int | None) -> None:
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        ai_enabled = cfg.ai_enabled
        keyword_overrides = cfg.intent_keywords

    products = await all_products()
    catalog_lines = await catalog_context_lines()

    result = await detect(
        text,
        ai_enabled=ai_enabled,
        keyword_overrides=keyword_overrides,
        catalog_lines=catalog_lines,
    )
    logger.info("Intent @{}: {} ({:.2f}, {})",
                thread.ig_username, result.intent, result.confidence, result.source)

    # annotate the stored inbound message for the Telegram transcript view
    if message_row_id is not None:
        async with db_session() as session:
            row = await session.get(Message, message_row_id)
            if row:
                row.intent = result.intent
                row.confidence = result.confidence

    # ---- active order flow takes precedence (resume gracefully)
    if thread.order_state:
        if result.intent == "human_request":
            await _handoff(thread, cfg, text)
            return
        step = state_machine.advance(dict(thread.order_state), text, products)
        await _run_order_flow(thread, step)
        return

    intent, confidence = result.intent, result.confidence

    if intent == "human_request":
        await _handoff(thread, cfg, text)
        return

    # low confidence => don't guess (greetings are harmless either way)
    if confidence < CONFIDENCE_THRESHOLD and intent != "greeting":
        await _handoff(thread, cfg, text)
        return

    if intent == "order_start":
        product = None
        if result.product_hint:
            m = matcher.match(result.product_hint, products)
            product = m.product if m.status == "match" else None
        if product is None:
            m = matcher.match(text, products)
            product = m.product if m.status == "match" else None
        step = state_machine.start(product, result.quantity_hint)
        await _run_order_flow(thread, step)
        return

    if intent == "price":
        query = result.product_hint or text
        await _send(thread, await replies.price_reply(query, products), intent)
        return

    if intent == "stock":
        query = result.product_hint or text
        await _send(thread, await replies.stock_reply(query, products), intent)
        return

    if intent == "shipping":
        await _send(thread, replies.shipping_reply(cfg), intent)
        return

    if intent == "greeting":
        await _send(thread, replies.greeting_reply(cfg), intent)
        return

    # order_info without an active flow, or "other" with high confidence
    await _handoff(thread, cfg, text)
