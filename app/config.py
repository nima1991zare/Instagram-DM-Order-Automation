"""Application configuration loaded from .env via pydantic-settings."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Instagram
    ig_username: str = ""
    ig_password: str = ""
    proxy_url: Optional[str] = None

    # Telegram
    bot_token: str = ""
    admin_ids: str = ""  # comma separated

    # automation
    ai_base_url: str = "https://api.provider.com/v1"
    ai_api_key: str = ""
    ai_model: str = "model-mini"

    # Payments
    zarinpal_merchant_id: str = ""
    zarinpal_sandbox: bool = False
    callback_base_url: str = ""
    callback_port: int = 8080

    # Database
    db_url: str = "sqlite+aiosqlite:///data/app.db"

    # Behavior & safety
    reply_delay_min: int = 20
    reply_delay_max: int = 90
    poll_interval_min: int = 60
    poll_interval_max: int = 120
    max_replies_per_hour: int = 30
    max_replies_per_day: int = 200
    business_hours: str = "09:00-21:00"
    tz: str = "Asia/Tehran"
    summary_hour: int = 21

    default_lang: str = "fa"
    dry_run: bool = True

    # ------------------------------------------------------------------
    @field_validator("proxy_url", mode="before")
    @classmethod
    def _empty_proxy(cls, v):
        return v or None

    @property
    def admin_id_list(self) -> list[int]:
        return [int(x) for x in self.admin_ids.replace(" ", "").split(",") if x]

    @property
    def ai_configured(self) -> bool:
        return bool(self.ai_api_key)

    @property
    def zarinpal_configured(self) -> bool:
        return bool(self.zarinpal_merchant_id and self.callback_base_url)

    @property
    def session_file(self) -> Path:
        return DATA_DIR / "ig_session.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
