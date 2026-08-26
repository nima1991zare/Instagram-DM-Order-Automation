from __future__ import annotations

from typing import Optional

from sqlalchemy import JSON, Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ShopSettings(Base):
    """Singleton row (id=1) holding all seller-editable behavior."""

    __tablename__ = "shop_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)

    shipping_text: Mapped[str] = mapped_column(Text, default="")
    greeting_text: Mapped[str] = mapped_column(Text, default="")
    fallback_text: Mapped[str] = mapped_column(Text, default="")

    business_hours: Mapped[str] = mapped_column(String(20), default="09:00-21:00")
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    reply_delay_min: Mapped[int] = mapped_column(Integer, default=20)
    reply_delay_max: Mapped[int] = mapped_column(Integer, default=90)
    max_replies_per_hour: Mapped[int] = mapped_column(Integer, default=30)
    max_replies_per_day: Mapped[int] = mapped_column(Integer, default=200)

    # {intent: [keyword, ...]} overrides merged over built-in defaults
    intent_keywords: Mapped[dict] = mapped_column(JSON, default=dict)

    handle_message_requests: Mapped[bool] = mapped_column(Boolean, default=False)

    # Kill switch persisted across restarts
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    pause_reason: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
