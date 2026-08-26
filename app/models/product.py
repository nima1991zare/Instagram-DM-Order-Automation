from __future__ import annotations

from typing import Optional

from sqlalchemy import JSON, BigInteger, Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    # extra names customers use for this product (fuzzy matching corpus)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    price: Mapped[int] = mapped_column(BigInteger, default=0)  # Toman
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
    photo_file_id: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    def all_names(self) -> list[str]:
        return [self.name, *(self.aliases or [])]
