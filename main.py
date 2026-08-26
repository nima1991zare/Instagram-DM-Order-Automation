"""Instagram DM Order Automation — entrypoint.

Starts: DB, safety systems, Instagram client (serialized worker), APScheduler
polling, Telegram admin bot, and (optionally) the payment callback server.

Graceful degradation by design:
- Telegram down  => Instagram handling keeps running.
- automation down        => keyword fallback mode.
- Challenge/ban  => kill switch pauses everything and alerts the seller.
"""
from __future__ import annotations

import asyncio
import sys

from loguru import logger

from app.bootstrap import ensure_shop_settings
from app.config import settings
from app.db import db_session, dispose_db, init_db
from app.logging_setup import setup_logging
from app.runtime import runtime


async def main() -> None:
    setup_logging()

    if not settings.bot_token or not settings.admin_id_list:
        logger.error("BOT_TOKEN / ADMIN_IDS missing in .env — cannot start")
        sys.exit(1)

    # ---------------- database
    await init_db()
    await ensure_shop_settings()

    # ---------------- safety systems
    from app.instagram.safety import RateLimiter, SafetyState
    from app.models import ShopSettings

    safety = SafetyState()
    async with db_session() as session:
        await safety.load(session)
        cfg = await session.get(ShopSettings, 1)
        limiter = RateLimiter(cfg.max_replies_per_hour, cfg.max_replies_per_day)
        await limiter.preload(session)
    runtime.safety = safety
    runtime.limiter = limiter

    # ---------------- instagram client (serialized worker)
    from app.instagram.client import IGClient
    from app.instagram.session import SessionManager

    session_manager = SessionManager()
    runtime.session_manager = session_manager
    runtime.ig = IGClient(session_manager, safety)

    # ---------------- telegram admin bot
    from app.telegram.bot import build_bot
    from app.telegram.handlers.onboarding import notify_challenge_code_needed

    bot, dp = build_bot()
    runtime.bot = bot
    session_manager.challenge_bridge.attach(
        asyncio.get_running_loop(), notify_challenge_code_needed)

    # ---------------- scheduler (randomized polling + maintenance)
    from app.jobs.scheduler import start_scheduler

    scheduler = start_scheduler()

    # ---------------- optional payment callback server
    from app.services.payments.callback_server import start_callback_server

    callback_runner = await start_callback_server()

    logger.info("System up. DRY_RUN={} | automation={} | payments={}",
                settings.dry_run,
                "on" if settings.ai_configured else "off (keyword fallback)",
                "zarinpal" if settings.zarinpal_configured else "off")

    # ---------------- run until stopped
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        logger.info("Shutting down…")
        scheduler.shutdown(wait=False)
        if callback_runner is not None:
            await callback_runner.cleanup()
        if session_manager.logged_in:
            try:
                await runtime.ig.call(session_manager.save_session_sync, timeout=15)
            except Exception:  # noqa: BLE001
                pass
        runtime.ig.shutdown()
        await bot.session.close()
        await dispose_db()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
