"""Catalog CRUD helpers shared by the pipeline and the admin bot."""
from __future__ import annotations

from sqlalchemy import select

from app.db import db_session
from app.models import Product
from app.utils.persian import format_toman


async def all_products() -> list[Product]:
    async with db_session() as session:
        return list((await session.execute(select(Product).order_by(Product.name))).scalars())


async def get_product(product_id: int) -> Product | None:
    async with db_session() as session:
        return await session.get(Product, product_id)


async def catalog_context_lines() -> list[str]:
    """Compact catalog description used as automation prompt context."""
    products = await all_products()
    return [
        f"{p.name} | {p.price} | {'in stock' if p.in_stock else 'OUT of stock'}"
        for p in products
    ]


async def catalog_examples(limit: int = 5) -> str:
    products = await all_products()
    return "\n".join(f"• {p.name} — {format_toman(p.price)}" for p in products[:limit])


async def upsert_product(
    name: str,
    *,
    aliases: list[str] | None = None,
    price: int = 0,
    in_stock: bool = True,
    photo_file_id: str | None = None,
    description: str | None = None,
) -> tuple[Product, bool]:
    """Insert or update by unique name. Returns (product, created)."""
    async with db_session() as session:
        existing = (await session.execute(
            select(Product).where(Product.name == name)
        )).scalar_one_or_none()
        if existing:
            existing.aliases = aliases if aliases is not None else existing.aliases
            existing.price = price
            existing.in_stock = in_stock
            if photo_file_id:
                existing.photo_file_id = photo_file_id
            if description is not None:
                existing.description = description
            return existing, False
        product = Product(
            name=name, aliases=aliases or [], price=price, in_stock=in_stock,
            photo_file_id=photo_file_id, description=description,
        )
        session.add(product)
        await session.flush()
        return product, True
