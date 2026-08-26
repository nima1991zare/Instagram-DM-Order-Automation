"""Push notifications to shop admins on Telegram.

Graceful degradation: a Telegram outage must never break Instagram handling —
every send is wrapped and failures are logged, not raised.
"""
from __future__ import annotations

from typing import Optional

from loguru import logger

from app.config import settings
from app.runtime import runtime


async def notify_admins(text: str, reply_markup=None, parse_mode: Optional[str] = None) -> None:
    bot = runtime.bot
    if bot is None:
        logger.warning("notify_admins skipped (bot not ready): {}", text[:120])
        return
    for admin_id in settings.admin_id_list:
        try:
            await bot.send_message(admin_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
        except Exception as exc:  # noqa: BLE001 — Telegram down must not stop Instagram
            logger.error("Failed to notify admin {}: {}", admin_id, exc)
