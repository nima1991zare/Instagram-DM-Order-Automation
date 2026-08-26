from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow


class Thread(Base):
    __tablename__ = "threads"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ig_thread_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    ig_user_id: Mapped[str] = mapped_column(String(64), index=True)
    ig_username: Mapped[str] = mapped_column(String(100), default="")

    # "auto" -> bot replies | "human" -> seller took over, bot is silent
    state: Mapped[str] = mapped_column(String(10), default="auto")

    # order capture state machine snapshot (None = no active order flow)
    order_state: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # "the boss will reply soon" already sent for the current human flag
    human_notified: Mapped[bool] = mapped_column(Boolean, default=False)

    last_msg_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
