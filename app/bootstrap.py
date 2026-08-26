"""Startup helpers: default settings row + runtime wiring."""
from __future__ import annotations

from loguru import logger

from app.db import db_session
from app.locales import tc
from app.models import ShopSettings


async def ensure_shop_settings() -> None:
    """Create the singleton settings row on first run, seeded with natural
    Persian defaults and the .env safety values."""
    from app.config import settings as env

    async with db_session() as session:
        row = await session.get(ShopSettings, 1)
        if row is not None:
            return
        row = ShopSettings(
            id=1,
            greeting_text=tc("default_greeting"),
            fallback_text=tc("default_fallback"),
            shipping_text=tc("default_shipping"),
            business_hours=env.business_hours,
            reply_delay_min=env.reply_delay_min,
            reply_delay_max=env.reply_delay_max,
            max_replies_per_hour=env.max_replies_per_hour,
            max_replies_per_day=env.max_replies_per_day,
        )
        session.add(row)
        logger.info("Shop settings initialised with defaults")
