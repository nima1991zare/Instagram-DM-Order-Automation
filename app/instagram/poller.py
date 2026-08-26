"""Inbox polling: reads unread threads and feeds the pipeline.

Safety behavior:
- Runs only when not paused and inside business hours.
- Skips group threads and (configurably) message requests.
- Idempotent: every IG message id is processed at most once.
- Threads under human takeover are recorded but never answered, and are left
  unread in the Instagram app so the seller notices them.
"""
from __future__ import annotations

from loguru import logger
from sqlalchemy import select

from app.db import db_session
from app.instagram.safety import within_business_hours
from app.instagram.sender import drain_outbox
from app.models import Message, ShopSettings, Thread, utcnow
from app.runtime import runtime
from app.services import pipeline


async def poll_once() -> None:
    from app.instagram.client import IGPausedError

    safety = runtime.safety
    if safety is None or runtime.ig is None:
        return
    if safety.paused:
        logger.debug("Poll skipped: paused ({})", safety.pause_reason)
        return
    if not runtime.session_manager.has_session_file() and not runtime.session_manager.logged_in:
        logger.debug("Poll skipped: no Instagram session yet (run onboarding)")
        return

    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        hours = cfg.business_hours
        handle_pending = cfg.handle_message_requests

    if not within_business_hours(hours):
        logger.debug("Poll skipped: outside business hours ({})", hours)
        return

    try:
        await runtime.ig.ensure_login()
        await drain_outbox()

        threads = await runtime.ig.unread_threads(amount=20)
        if handle_pending:
            try:
                threads += await runtime.ig.pending_threads(amount=10)
            except IGPausedError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("Pending inbox fetch failed: {}", exc)

        logger.debug("Poll: {} unread thread(s)", len(threads))
        for th in threads:
            await _process_thread(th)
            if runtime.safety.paused:
                break
    except IGPausedError:
        logger.warning("Polling interrupted: kill switch active")
    except Exception as exc:  # noqa: BLE001
        logger.error("Poll cycle error: {}", exc)


async def _process_thread(th) -> None:
    # ---- skip groups: reply-only policy is for 1:1 customer chats
    users = getattr(th, "users", []) or []
    if len(users) != 1:
        logger.debug("Skipping group/system thread {}", getattr(th, "id", "?"))
        return

    customer = users[0]
    ig_thread_id = str(th.id)
    self_id = runtime.session_manager.self_user_id

    async with db_session() as session:
        thread = (await session.execute(
            select(Thread).where(Thread.ig_thread_id == ig_thread_id)
        )).scalar_one_or_none()
        if thread is None:
            thread = Thread(
                ig_thread_id=ig_thread_id,
                ig_user_id=str(customer.pk),
                ig_username=customer.username or "",
            )
            session.add(thread)
            await session.flush()
        else:
            thread.ig_username = customer.username or thread.ig_username
        thread_id = thread.id
        thread_state = thread.state

    # ---- collect new inbound text messages (oldest first), idempotently
    raw_messages = sorted(
        getattr(th, "messages", []) or [],
        key=lambda m: getattr(m, "timestamp", 0) or 0,
    )
    new_texts: list[str] = []
    last_row_id: int | None = None
    had_unparseable = False

    async with db_session() as session:
        for m in raw_messages:
            if self_id and str(getattr(m, "user_id", "")) == self_id:
                continue  # our own outbound message
            ig_msg_id = str(getattr(m, "id", "") or "")
            if not ig_msg_id:
                continue
            exists = (await session.execute(
                select(Message.id).where(Message.ig_message_id == ig_msg_id)
            )).scalar_one_or_none()
            if exists is not None:
                continue
            text = (getattr(m, "text", None) or "").strip()
            row = Message(
                thread_id=thread_id,
                ig_message_id=ig_msg_id,
                direction="in",
                text=text,
                auto=False,
            )
            session.add(row)
            await session.flush()
            if text:
                new_texts.append(text)
                last_row_id = row.id
            else:
                had_unparseable = True

        db_thread = await session.get(Thread, thread_id)
        db_thread.last_msg_at = utcnow()

    if not new_texts and not had_unparseable:
        return

    if thread_state == "human":
        logger.debug("Thread @{} under human takeover — stored only", customer.username)
        return  # do not reply, do not mark seen

    async with db_session() as session:
        thread = await session.get(Thread, thread_id)

    if new_texts:
        combined = "\n".join(new_texts)
        await pipeline.handle_incoming(thread, combined, last_row_id)
    else:
        await pipeline.handle_unparseable(thread)

    await runtime.ig.mark_seen(ig_thread_id)
