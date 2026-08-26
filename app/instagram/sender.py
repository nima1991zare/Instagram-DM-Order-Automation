"""Single choke-point for every outbound Instagram message.

Applies: kill switch, human-like delays, hard rate limits (queue + seller alert
when exhausted), DRY_RUN, and DB logging of each auto-reply.
"""
from __future__ import annotations

import asyncio
from datetime import timedelta

from loguru import logger
from sqlalchemy import select

from app.db import db_session
from app.instagram.safety import count_queued, human_delay_seconds
from app.locales import t
from app.models import Event, Message, Outbox, ShopSettings, Thread, utcnow
from app.notify import notify_admins
from app.runtime import runtime

_last_limit_alert: list = [None]  # module-level throttle for the "queue full" alert


async def _alert_rate_limited() -> None:
    now = utcnow()
    if _last_limit_alert[0] and now - _last_limit_alert[0] < timedelta(hours=1):
        return
    _last_limit_alert[0] = now
    async with db_session() as session:
        queued = await count_queued(session)
        session.add(Event(type="rate_limit_hit", payload={"queued": queued}))
    await notify_admins(t("alert_rate_limited", count=queued))


async def send_dm(
    thread: Thread,
    text: str,
    *,
    human_like: bool = True,
    auto: bool = True,
    intent: str | None = None,
    queue_if_limited: bool = True,
) -> str:
    """Send (or queue) a reply into a thread. Returns 'sent' | 'queued'.

    Raises IGPausedError when the kill switch is on (callers surface it to the admin).
    """
    from app.instagram.client import IGPausedError, IGRateLimitedError

    ig = runtime.ig
    if ig is None:
        raise RuntimeError("Instagram client not initialised")
    if runtime.safety.paused:
        raise IGPausedError(runtime.safety.pause_reason or "paused")

    if human_like:
        async with db_session() as session:
            cfg = await session.get(ShopSettings, 1)
            dmin, dmax = cfg.reply_delay_min, cfg.reply_delay_max
        delay = human_delay_seconds(text, dmin, dmax)
        logger.debug("Human-like delay {:.1f}s before replying to thread {}", delay, thread.ig_thread_id)
        await asyncio.sleep(delay)
        if runtime.safety.paused:  # kill switch may have been hit while sleeping
            raise IGPausedError(runtime.safety.pause_reason or "paused")

    if not await runtime.limiter.try_acquire():
        if not queue_if_limited:
            raise IGRateLimitedError("reply rate limit exhausted")
        async with db_session() as session:
            session.add(Outbox(thread_id=thread.id, text=text))
        await _alert_rate_limited()
        logger.warning("Rate limit hit — queued reply for thread {}", thread.ig_thread_id)
        return "queued"

    ig_msg_id = await ig.send_reply(thread.ig_thread_id, text)
    async with db_session() as session:
        session.add(Message(
            thread_id=thread.id,
            ig_message_id=ig_msg_id,
            direction="out",
            text=text,
            intent=intent,
            auto=auto,
        ))
    logger.info("Reply {} to @{} ({} chars, auto={})",
                "logged [DRY_RUN]" if ig_msg_id is None else "sent",
                thread.ig_username, len(text), auto)
    return "sent"


async def drain_outbox(max_items: int = 5) -> int:
    """Send queued replies while tokens are available. Called each poll cycle."""
    from app.instagram.client import IGPausedError

    sent = 0
    async with db_session() as session:
        rows = (await session.execute(
            select(Outbox).where(Outbox.sent.is_(False)).order_by(Outbox.id).limit(max_items)
        )).scalars().all()
        pending = [(o.id, o.thread_id, o.text) for o in rows]

    for outbox_id, thread_id, text in pending:
        async with db_session() as session:
            thread = await session.get(Thread, thread_id)
        if thread is None:
            continue
        try:
            result = await send_dm(thread, text, human_like=True, auto=True,
                                   queue_if_limited=False)
        except IGPausedError:
            break
        except Exception as exc:  # noqa: BLE001 — includes IGRateLimitedError
            logger.debug("Outbox drain stopped: {}", exc)
            break
        if result == "sent":
            async with db_session() as session:
                row = await session.get(Outbox, outbox_id)
                if row:
                    row.sent = True
            sent += 1
    return sent
