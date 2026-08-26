from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow

# new -> approved -> paid -> shipped -> done   |   rejected (terminal)
ORDER_STATUSES = ["new", "approved", "paid", "shipped", "done", "rejected"]


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("threads.id"), index=True)
    # [{product_id, name, price, qty}]
    items: Mapped[list] = mapped_column(JSON, default=list)
    total: Mapped[int] = mapped_column(BigInteger, default=0)  # Toman
    # {name, phone, address, ig_username}
    customer: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(15), default="new", index=True)
    payment_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    payment_authority: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
