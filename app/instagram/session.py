"""instagrapi session lifecycle: persistent session file, device settings, proxy,
challenge bridging to Telegram. NEVER re-logins on every poll.

Security: session file is chmod 600; credentials never appear in logs.
"""
from __future__ import annotations

import asyncio
import os
import stat
import threading
from typing import Optional

from instagrapi import Client
from instagrapi.exceptions import (
    ChallengeRequired,
    LoginRequired,
    TwoFactorRequired,
)
from loguru import logger

from app.config import settings


class ChallengeBridge:
    """Blocks the (executor) login thread until an admin submits the challenge
    code via Telegram, or times out."""

    TIMEOUT = 300  # seconds

    def __init__(self) -> None:
        self._event = threading.Event()
        self._code: Optional[str] = None
        self.waiting: bool = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._on_code_requested = None  # async callable

    def attach(self, loop: asyncio.AbstractEventLoop, on_code_requested) -> None:
        self._loop = loop
        self._on_code_requested = on_code_requested

    def handler(self, username: str, choice) -> str:
        """instagrapi challenge_code_handler — runs inside the executor thread."""
        self.waiting = True
        self._event.clear()
        self._code = None
        logger.warning("Instagram challenge triggered; waiting for code from admin")
        if self._loop and self._on_code_requested:
            asyncio.run_coroutine_threadsafe(self._on_code_requested(), self._loop)
        if not self._event.wait(timeout=self.TIMEOUT):
            self.waiting = False
            raise TimeoutError("Challenge code was not provided in time")
        self.waiting = False
        return self._code or ""

    def submit(self, code: str) -> None:
        self._code = code.strip()
        self._event.set()


class SessionManager:
    """Owns the (synchronous) instagrapi Client. All calls to it must go through
    IGClient's serialized executor."""

    def __init__(self) -> None:
        self.client = Client()
        self.client.delay_range = [1, 3]  # jitter inside instagrapi itself
        self.challenge_bridge = ChallengeBridge()
        self.client.challenge_code_handler = self.challenge_bridge.handler
        self.logged_in = False
        if settings.proxy_url:
            self.client.set_proxy(settings.proxy_url)
            logger.info("Proxy configured for Instagram client")
        else:
            logger.warning("No proxy configured — a residential/mobile proxy is strongly advised")

    # ------------------------------------------------------------------
    def _secure_session_file(self) -> None:
        try:
            os.chmod(settings.session_file, stat.S_IRUSR | stat.S_IWUSR)  # 600
        except OSError:  # pragma: no cover — best effort on Windows
            pass

    def has_session_file(self) -> bool:
        return settings.session_file.exists()

    # ------------------------------------------------------------------
    def login_sync(self, force: bool = False) -> None:
        """Blocking login — call ONLY from the serialized executor.

        Strategy: reuse the persisted session (device settings included) and only
        fall back to a credential login when the session is missing/invalid.
        """
        if self.logged_in and not force:
            return

        if self.has_session_file():
            try:
                self.client.load_settings(str(settings.session_file))
                if settings.proxy_url:
                    self.client.set_proxy(settings.proxy_url)
                # cheap validity check that does not spam login endpoints
                self.client.get_timeline_feed()
                self.logged_in = True
                logger.info("Instagram session restored from file")
                return
            except LoginRequired:
                logger.warning("Persisted session expired; performing credential login")
            except ChallengeRequired:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("Session restore failed ({}); performing credential login", exc)

        if not settings.ig_username or not settings.ig_password:
            raise RuntimeError("IG_USERNAME / IG_PASSWORD not configured in .env")

        # keep device identity stable across logins (reduces challenge probability)
        old_settings = None
        try:
            if self.has_session_file():
                old_settings = self.client.get_settings()
        except Exception:  # noqa: BLE001
            old_settings = None
        if old_settings:
            self.client.set_settings({})
            self.client.set_uuids(old_settings.get("uuids") or {})
        if settings.proxy_url:
            self.client.set_proxy(settings.proxy_url)

        try:
            self.client.login(settings.ig_username, settings.ig_password)
        except TwoFactorRequired:
            raise RuntimeError(
                "Two-factor auth via authenticator app is enabled. "
                "Use SMS/e-mail challenge or temporarily switch 2FA method."
            )
        self.client.dump_settings(str(settings.session_file))
        self._secure_session_file()
        self.logged_in = True
        logger.info("Instagram credential login OK; session persisted")

    def save_session_sync(self) -> None:
        try:
            self.client.dump_settings(str(settings.session_file))
            self._secure_session_file()
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to persist session: {}", exc)

    @property
    def self_user_id(self) -> Optional[str]:
        try:
            return str(self.client.user_id) if self.client.user_id else None
        except Exception:  # noqa: BLE001
            return None
