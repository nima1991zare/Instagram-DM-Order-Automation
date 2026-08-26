"""APScheduler wiring: randomized-interval polling + maintenance jobs.

The poll job reschedules itself with a fresh random delay after every run,
so the polling cadence never forms a detectable fixed pattern.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

from app.config import settings
from app.instagram.safety import next_poll_interval
from app.jobs.daily_summary import send_daily_summary
from app.runtime import runtime

POLL_JOB_ID = "ig_poll"


async def _poll_job() -> None:
    from app.instagram.poller import poll_once

    try:
        await poll_once()
    finally:
        _schedule_next_poll()


def _schedule_next_poll() -> None:
    scheduler = runtime.scheduler
    if scheduler is None or not scheduler.running:
        return
    delay = next_poll_interval()
    scheduler.add_job(
        _poll_job,
        trigger="date",
        run_date=datetime.now(scheduler.timezone) + timedelta(seconds=delay),
        id=POLL_JOB_ID,
        replace_existing=True,
        misfire_grace_time=60,
        max_instances=1,
    )
    logger.debug("Next poll in {:.0f}s", delay)


async def _persist_session_job() -> None:
    """Keep device/session state fresh on disk (never re-login)."""
    sm = runtime.session_manager
    ig = runtime.ig
    if sm and ig and sm.logged_in:
        try:
            await ig.call(sm.save_session_sync)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Session persist skipped: {}", exc)


def start_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.tz)
    runtime.scheduler = scheduler

    scheduler.add_job(send_daily_summary, trigger="cron",
                      hour=settings.summary_hour, minute=0, id="daily_summary")
    scheduler.add_job(_persist_session_job, trigger="interval",
                      hours=6, id="persist_session")

    scheduler.start()
    _schedule_next_poll()
    logger.info("Scheduler started (poll {}-{}s, summary at {}:00 {})",
                settings.poll_interval_min, settings.poll_interval_max,
                settings.summary_hour, settings.tz)
    return scheduler
