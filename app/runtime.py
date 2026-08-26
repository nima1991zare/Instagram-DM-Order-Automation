"""Process-wide runtime container. Populated once in main.py; avoids circular imports."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:  # pragma: no cover
    from aiogram import Bot
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    from app.instagram.client import IGClient
    from app.instagram.safety import RateLimiter, SafetyState
    from app.instagram.session import SessionManager


class Runtime:
    bot: Optional["Bot"] = None
    ig: Optional["IGClient"] = None
    session_manager: Optional["SessionManager"] = None
    safety: Optional["SafetyState"] = None
    limiter: Optional["RateLimiter"] = None
    scheduler: Optional["AsyncIOScheduler"] = None


runtime = Runtime()
