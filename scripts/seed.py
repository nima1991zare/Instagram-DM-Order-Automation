"""Seed the database with 3 demo products (idempotent).

Run:  python -m scripts.seed
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger  # noqa: E402

from app.bootstrap import ensure_shop_settings  # noqa: E402
from app.db import dispose_db, init_db  # noqa: E402
from app.services.catalog.service import upsert_product  # noqa: E402

DEMO_PRODUCTS = [
    {
        "name": "کیف چرم دست‌دوز",
        "aliases": ["کیف چرمی", "کیف دوشی", "کیف چرم طبیعی", "kif charm"],
        "price": 1_250_000,
        "in_stock": True,
        "description": "چرم طبیعی بزی، دوخت دست، بند قابل تنظیم. رنگ‌های قهوه‌ای و مشکی.",
    },
    {
        "name": "شال نخی گلدار",
        "aliases": ["شال نخی", "شال گلدار", "روسری نخی", "shal nakhi"],
        "price": 480_000,
        "in_stock": True,
        "description": "نخ درجه یک، عرض ۷۵ سانت، مناسب چهارفصل. طرح گل‌های ریز.",
    },
    {
        "name": "ست دستبند سنگ اونیکس",
        "aliases": ["دستبند اونیکس", "دستبند سنگ", "ست دستبند", "dastband"],
        "price": 320_000,
        "in_stock": False,
        "description": "سنگ اونیکس اصل با مهره‌های استیل. ست دوتایی زنانه/مردانه.",
    },
]


async def seed() -> None:
    await init_db()
    await ensure_shop_settings()
    for item in DEMO_PRODUCTS:
        product, created = await upsert_product(
            item["name"],
            aliases=item["aliases"],
            price=item["price"],
            in_stock=item["in_stock"],
            description=item["description"],
        )
        logger.info("{} product: {}", "Created" if created else "Updated", product.name)
    await dispose_db()
    logger.info("Seed complete — 3 demo products ready.")


if __name__ == "__main__":
    asyncio.run(seed())
