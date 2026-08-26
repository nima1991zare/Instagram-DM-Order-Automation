"""Daily seller report: orders, revenue, waiting threads, auto replies."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from loguru import logger
from sqlalchemy import func, select

from app.db import db_session
from app.locales import t
from app.models import Message, Order, Thread
from app.notify import notify_admins
from app.utils.persian import format_number, format_toman

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore


def _today_start_utc() -> datetime:
    from app.config import settings

    tz = ZoneInfo(settings.tz) if ZoneInfo else timezone.utc
    local_now = datetime.now(tz)
    local_midnight = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return local_midnight.astimezone(timezone.utc).replace(tzinfo=None)


async def send_daily_summary() -> None:
    since = _today_start_utc()
    async with db_session() as session:
        orders_count = (await session.execute(
            select(func.count()).select_from(Order).where(Order.created_at >= since)
        )).scalar() or 0
        revenue = (await session.execute(
            select(func.coalesce(func.sum(Order.total), 0)).where(
                Order.created_at >= since,
                Order.status.in_(["approved", "paid", "shipped", "done"]),
            )
        )).scalar() or 0
        waiting = (await session.execute(
            select(func.count()).select_from(Thread).where(Thread.state == "human")
        )).scalar() or 0
        auto_replies = (await session.execute(
            select(func.count()).select_from(Message).where(
                Message.direction == "out",
                Message.auto.is_(True),
                Message.ts >= since,
            )
        )).scalar() or 0

    await notify_admins(t(
        "daily_summary",
        orders=format_number(orders_count),
        revenue=format_toman(revenue),
        waiting=format_number(waiting),
        auto_replies=format_number(auto_replies),
    ))
    logger.info("Daily summary sent ({} orders, {} auto replies)", orders_count, auto_replies)
