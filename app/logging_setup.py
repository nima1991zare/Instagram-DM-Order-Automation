"""Loguru setup with credential redaction. No plaintext secrets ever hit the logs."""
from __future__ import annotations

import sys

from loguru import logger

from app.config import DATA_DIR, settings

_SECRETS: list[str] = []


def _collect_secrets() -> None:
    for value in (settings.ig_password, settings.ai_api_key, settings.bot_token,
                  settings.zarinpal_merchant_id):
        if value and len(value) >= 4:
            _SECRETS.append(value)
    if settings.proxy_url and "@" in settings.proxy_url:
        # redact user:pass part of proxy
        creds = settings.proxy_url.split("://", 1)[-1].rsplit("@", 1)[0]
        if creds:
            _SECRETS.append(creds)


def _redact(record: dict) -> bool:
    msg = record["message"]
    for secret in _SECRETS:
        if secret in msg:
            record["message"] = msg = msg.replace(secret, "***REDACTED***")
    return True


def setup_logging() -> None:
    _collect_secrets()
    logger.remove()
    logger.add(sys.stderr, level="INFO", filter=_redact,
               format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level:<8}</level> | "
                      "<cyan>{name}</cyan> - <level>{message}</level>")
    logger.add(DATA_DIR / "app.log", rotation="10 MB", retention="14 days",
               level="DEBUG", filter=_redact, encoding="utf-8")
    logger.info("Logging initialised (dry_run={})", settings.dry_run)
