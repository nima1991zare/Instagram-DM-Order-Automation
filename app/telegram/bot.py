"""Telegram admin bot assembly."""
from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

from app.config import settings
from app.telegram.handlers import build_root_router
from app.telegram.middlewares import AdminOnlyMiddleware


def build_bot() -> tuple[Bot, Dispatcher]:
    bot = Bot(token=settings.bot_token,
              default=DefaultBotProperties(parse_mode=None))
    dp = Dispatcher(storage=MemoryStorage())

    guard = AdminOnlyMiddleware()
    dp.message.middleware(guard)
    dp.callback_query.middleware(guard)

    dp.include_router(build_root_router())
    return bot, dp
