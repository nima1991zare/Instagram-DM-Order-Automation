"""Account-safety core: hard rate limits, kill switch, business hours, human-like delays.

This module is the heart of the product. Instagram private-API usage is risky;
everything that touches the wire must pass through these guards.
"""
from __future__ import annotations

import asyncio
import random
import re
from collections import deque
from datetime import datetime, time, timedelta

from loguru import logger
from sqlalchemy import func, select

from app.config import settings
from app.locales import t
from app.models import Event, Message, ShopSettings, utcnow

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

_HOURS_RE = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$")


def parse_business_hours(spec: str) -> tuple[time, time] | None:
    """'09:00-21:00' -> (time, time). None/invalid/'-' => always open."""
    spec = (spec or "").strip()
    m = _HOURS_RE.match(spec)
    if not m:
        return None
    h1, m1, h2, m2 = (int(g) for g in m.groups())
    if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
        return None
    return time(h1, m1), time(h2, m2)


def within_business_hours(spec: str) -> bool:
    parsed = parse_business_hours(spec)
    if parsed is None:
        return True
    start, end = parsed
    tz = ZoneInfo(settings.tz) if ZoneInfo else None
    now = datetime.now(tz).time()
    if start <= end:
        return start <= now <= end
    return now >= start or now <= end  # overnight window e.g. 22:00-06:00


class RateLimiter:
    """Sliding-window token bucket over the last hour and last day.

    Counts are pre-loaded from the DB at startup, so a restart cannot be used
    to sneak past the limits.
    """

    def __init__(self, per_hour: int, per_day: int) -> None:
        self.per_hour = per_hour
        self.per_day = per_day
        self._stamps: deque[datetime] = deque()
        self._lock = asyncio.Lock()

    def configure(self, per_hour: int, per_day: int) -> None:
        self.per_hour = per_hour
        self.per_day = per_day

    async def preload(self, session) -> None:
        since = utcnow() - timedelta(days=1)
        rows = await session.execute(
            select(Message.ts).where(Message.direction == "out", Message.ts >= since)
        )
        for (ts,) in rows:
            self._stamps.append(ts)
        logger.info("RateLimiter preloaded {} outbound stamps from last 24h", len(self._stamps))

    def _prune(self) -> None:
        cutoff = utcnow() - timedelta(days=1)
        while self._stamps and self._stamps[0] < cutoff:
            self._stamps.popleft()

    def usage(self) -> tuple[int, int]:
        self._prune()
        hour_cutoff = utcnow() - timedelta(hours=1)
        hour_count = sum(1 for ts in self._stamps if ts >= hour_cutoff)
        return hour_count, len(self._stamps)

    async def try_acquire(self) -> bool:
        async with self._lock:
            hour_count, day_count = self.usage()
            if hour_count >= self.per_hour or day_count >= self.per_day:
                return False
            self._stamps.append(utcnow())
            return True


class SafetyState:
    """Kill switch + failure tracking. Auto-pauses on challenge/feedback/login
    errors or 3 consecutive API failures. Persisted to shop_settings."""

    AUTO_PAUSE_FAILURES = 3

    def __init__(self) -> None:
        self.paused: bool = False
        self.pause_reason: str | None = None
        self.consecutive_failures: int = 0
        self._lock = asyncio.Lock()

    async def load(self, session) -> None:
        row = await session.get(ShopSettings, 1)
        if row is not None:
            self.paused = row.paused
            self.pause_reason = row.pause_reason
        if self.paused:
            logger.warning("Starting in PAUSED state (reason: {})", self.pause_reason)

    async def pause(self, reason: str, alert: bool = True) -> None:
        from app.db import db_session
        from app.notify import notify_admins

        async with self._lock:
            already = self.paused
            self.paused = True
            self.pause_reason = reason
        async with db_session() as session:
            row = await session.get(ShopSettings, 1)
            if row:
                row.paused = True
                row.pause_reason = reason
            session.add(Event(type="pause", payload={"reason": reason}))
        logger.warning("Instagram activity PAUSED: {}", reason)
        if alert and not already:
            guide = t("challenge_guide") if "challenge" in reason or "feedback" in reason else ""
            await notify_admins(t("alert_paused", reason=reason, guide=guide))

    async def resume(self) -> None:
        from app.db import db_session

        async with self._lock:
            self.paused = False
            self.pause_reason = None
            self.consecutive_failures = 0
        async with db_session() as session:
            row = await session.get(ShopSettings, 1)
            if row:
                row.paused = False
                row.pause_reason = None
            session.add(Event(type="resume", payload={}))
        logger.info("Instagram activity RESUMED")

    def record_success(self) -> None:
        self.consecutive_failures = 0

    async def record_failure(self, error: str) -> None:
        self.consecutive_failures += 1
        logger.error("IG API failure #{}: {}", self.consecutive_failures, error)
        if self.consecutive_failures >= self.AUTO_PAUSE_FAILURES and not self.paused:
            await self.pause(f"{self.consecutive_failures} consecutive API failures ({error[:80]})")


def human_delay_seconds(reply_text: str, delay_min: int, delay_max: int) -> float:
    """Random base delay + typing time proportional to reply length (~15 chars/s)."""
    base = random.uniform(delay_min, delay_max)
    typing = min(len(reply_text) / 15.0, 45.0)
    return base + typing


def next_poll_interval() -> float:
    return random.uniform(settings.poll_interval_min, settings.poll_interval_max)


async def count_queued(session) -> int:
    from app.models import Outbox

    result = await session.execute(
        select(func.count()).select_from(Outbox).where(Outbox.sent.is_(False))
    )
    return int(result.scalar() or 0)
