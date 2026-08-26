"""Admin-only guard: every update must come from an ADMIN_IDS member."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.config import settings
from app.locales import t


class AdminOnlyMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None or user.id not in settings.admin_id_list:
            if isinstance(event, Message):
                await event.answer(t("not_admin"))
            elif isinstance(event, CallbackQuery):
                await event.answer(t("not_admin"), show_alert=True)
            return None
        return await handler(event, data)
