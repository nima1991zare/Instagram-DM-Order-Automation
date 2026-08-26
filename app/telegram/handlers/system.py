"""System control: kill switch (/pause /resume), status, usage vs limits."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.config import settings
from app.db import db_session
from app.instagram.safety import count_queued
from app.locales import t
from app.models import ShopSettings
from app.runtime import runtime
from app.telegram.keyboards import system_kb

router = Router(name="system")


async def _status_text() -> str:
    safety = runtime.safety
    limiter = runtime.limiter
    sm = runtime.session_manager

    hour_used, day_used = limiter.usage() if limiter else (0, 0)
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        queued = await count_queued(session)

    if safety and safety.paused:
        ig_state = t("ig_paused", reason=safety.pause_reason or "-")
    else:
        ig_state = t("ig_running")
    session_state = t("session_ok") if (sm and sm.has_session_file()) else t("session_missing")
    return t("system_menu",
             ig_state=ig_state,
             dry=t("on") if settings.dry_run else t("off"),
             day_used=day_used, day_limit=cfg.max_replies_per_day,
             hour_used=hour_used, hour_limit=cfg.max_replies_per_hour,
             queued=queued,
             session=session_state)


async def _show(target, edit: bool = True) -> None:
    paused = bool(runtime.safety and runtime.safety.paused)
    has_session = bool(runtime.session_manager and runtime.session_manager.has_session_file())
    text = await _status_text()
    kb = system_kb(paused, has_session)
    if edit:
        await target.edit_text(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


@router.callback_query(F.data == "sys:menu")
async def cb_menu(callback: CallbackQuery) -> None:
    await _show(callback.message)
    await callback.answer()


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    await _show(message, edit=False)


# ---------------------------------------------------------------- kill switch
@router.message(Command("pause"))
async def cmd_pause(message: Message) -> None:
    await runtime.safety.pause("manual pause by admin", alert=False)
    await message.answer(t("paused_ok"))


@router.message(Command("resume"))
async def cmd_resume(message: Message) -> None:
    await runtime.safety.resume()
    await message.answer(t("resumed_ok"))


@router.callback_query(F.data == "sys:pause")
async def cb_pause(callback: CallbackQuery) -> None:
    await runtime.safety.pause("manual pause by admin", alert=False)
    await callback.answer(t("paused_ok"), show_alert=True)
    await _show(callback.message)


@router.callback_query(F.data == "sys:resume")
async def cb_resume(callback: CallbackQuery) -> None:
    await runtime.safety.resume()
    await callback.answer(t("resumed_ok"), show_alert=True)
    await _show(callback.message)
