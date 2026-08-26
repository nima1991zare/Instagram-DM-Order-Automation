"""Serialized, safety-wrapped access to instagrapi.

Rules enforced here:
- ONE worker thread => no parallel hits on Instagram, ever.
- Every call has a timeout.
- Challenge / feedback / login errors trip the kill switch immediately.
- 3 consecutive failures of any kind => auto-pause.
- DRY_RUN mode logs intended sends without touching the wire.
- REPLY-ONLY: the only write operations exposed are direct_answer/seen.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional

from instagrapi.exceptions import (
    ChallengeRequired,
    FeedbackRequired,
    LoginRequired,
    PleaseWaitFewMinutes,
)
from loguru import logger

from app.config import settings
from app.instagram.safety import SafetyState
from app.instagram.session import SessionManager

CALL_TIMEOUT = 60  # seconds


class IGPausedError(RuntimeError):
    """Raised when the kill switch is active."""


class IGRateLimitedError(RuntimeError):
    """Raised when the local token bucket is empty (caller should queue)."""


class IGClient:
    def __init__(self, session_manager: SessionManager, safety: SafetyState) -> None:
        self.sm = session_manager
        self.safety = safety
        # single worker => strict serialization of ALL Instagram traffic
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ig")

    # ------------------------------------------------------------------
    async def call(self, fn: Callable, *args: Any, timeout: int = CALL_TIMEOUT, **kwargs: Any):
        """Run a blocking instagrapi function on the serialized worker with
        timeout + safety classification."""
        if self.safety.paused:
            raise IGPausedError(self.safety.pause_reason or "paused")
        loop = asyncio.get_running_loop()
        try:
            result = await asyncio.wait_for(
                loop.run_in_executor(self._executor, lambda: fn(*args, **kwargs)),
                timeout=timeout,
            )
        except ChallengeRequired as exc:
            await self.safety.pause("challenge_required")
            raise IGPausedError("challenge_required") from exc
        except FeedbackRequired as exc:
            await self.safety.pause("feedback_required")
            raise IGPausedError("feedback_required") from exc
        except LoginRequired as exc:
            await self.safety.pause("login_required (session invalid)")
            raise IGPausedError("login_required") from exc
        except PleaseWaitFewMinutes as exc:
            await self.safety.record_failure("please_wait_few_minutes")
            raise
        except asyncio.TimeoutError:
            await self.safety.record_failure(f"timeout calling {getattr(fn, '__name__', fn)}")
            raise
        except Exception as exc:  # noqa: BLE001
            await self.safety.record_failure(str(exc))
            raise
        self.safety.record_success()
        return result

    # ------------------------------------------------------------------ reads
    async def ensure_login(self, force: bool = False) -> None:
        await self.call(self.sm.login_sync, force, timeout=180)

    async def unread_threads(self, amount: int = 20) -> list:
        return await self.call(
            self.sm.client.direct_threads, amount, "unread", 10, timeout=90
        )  # (amount, selected_filter, thread_message_limit)

    async def pending_threads(self, amount: int = 10) -> list:
        return await self.call(self.sm.client.direct_pending_inbox, amount, timeout=90)

    async def thread_messages(self, thread_id: str, amount: int = 20) -> list:
        return await self.call(self.sm.client.direct_messages, thread_id, amount)

    # ------------------------------------------------------------------ writes (reply-only!)
    async def send_reply(self, thread_id: str, text: str) -> Optional[str]:
        """Reply into an existing thread. Returns the IG message id (or None in DRY_RUN)."""
        if settings.dry_run:
            logger.info("[DRY_RUN] Would reply to thread {}: {}", thread_id, text)
            return None
        msg = await self.call(self.sm.client.direct_answer, int(thread_id), text)
        return str(getattr(msg, "id", "")) or None

    async def mark_seen(self, thread_id: str) -> None:
        if settings.dry_run:
            logger.info("[DRY_RUN] Would mark thread {} seen", thread_id)
            return
        try:
            await self.call(self.sm.client.direct_send_seen, int(thread_id))
        except IGPausedError:
            raise
        except Exception as exc:  # noqa: BLE001 — seen failures are non-fatal
            logger.warning("mark_seen failed for {}: {}", thread_id, exc)

    async def send_self_test(self, text: str) -> None:
        """Onboarding-only: DM to our own account to verify the pipe."""
        if settings.dry_run:
            logger.info("[DRY_RUN] Would send self-test message: {}", text)
            return
        uid = self.sm.self_user_id
        if not uid:
            raise RuntimeError("Not logged in")
        await self.call(self.sm.client.direct_send, text, [int(uid)])

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
