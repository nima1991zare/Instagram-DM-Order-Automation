"""First-run onboarding wizard: Instagram login (with challenge handling),
proxy sanity check, catalog hint, test message to self."""
from __future__ import annotations

import asyncio

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message
from loguru import logger

from app.config import settings
from app.locales import t
from app.notify import notify_admins
from app.runtime import runtime
from app.telegram.keyboards import onboarding_kb, system_kb

router = Router(name="onboarding")

_login_lock = asyncio.Lock()


def _challenge_waiting(message: Message) -> bool:
    sm = runtime.session_manager
    return bool(sm and sm.challenge_bridge.waiting and message.text)


@router.message(_challenge_waiting)
async def challenge_code_input(message: Message) -> None:
    """While instagrapi waits for a challenge code, any admin text is the code."""
    runtime.session_manager.challenge_bridge.submit(message.text.strip())
    await message.answer("⏳ …")


@router.callback_query(F.data == "ob:start")
async def cb_start(callback: CallbackQuery) -> None:
    text = t("onboard_start",
             username=settings.ig_username or "?",
             proxy=(settings.proxy_url.split("@")[-1] if settings.proxy_url else "—"))
    if not settings.proxy_url:
        text += "\n\n" + t("no_proxy_warning")
    await callback.message.edit_text(text, reply_markup=onboarding_kb())
    await callback.answer()


@router.callback_query(F.data == "ob:login")
async def cb_login(callback: CallbackQuery) -> None:
    await callback.answer()
    if _login_lock.locked():
        return
    await callback.message.answer(t("onboard_logging_in"))
    asyncio.create_task(_do_login(callback.message))


async def _do_login(message: Message) -> None:
    async with _login_lock:
        try:
            if runtime.safety.paused:
                await runtime.safety.resume()
            await runtime.ig.ensure_login(force=True)
            await message.answer(t("onboard_login_ok"))
            await message.answer(
                await _system_status_stub(),
                reply_markup=system_kb(paused=False, has_session=True))
        except Exception as exc:  # noqa: BLE001
            logger.error("Onboarding login failed: {}", exc)
            if "timeout" in str(exc).lower() and runtime.session_manager.challenge_bridge.waiting:
                await message.answer(t("onboard_challenge_timeout"))
            else:
                await message.answer(t("onboard_login_failed", error=str(exc)[:200]))


async def _system_status_stub() -> str:
    from app.telegram.handlers.system import _status_text
    return await _status_text()


@router.callback_query(F.data == "ob:test")
async def cb_test(callback: CallbackQuery) -> None:
    try:
        await runtime.ig.ensure_login()
        await runtime.ig.send_self_test(
            "✅ تست اتصال ربات فروشگاه — این پیام از سیستم خودکار ارسال شده است.")
        await callback.answer(t("onboard_test_sent"), show_alert=True)
    except Exception as exc:  # noqa: BLE001
        await callback.answer(str(exc)[:180], show_alert=True)


async def notify_challenge_code_needed() -> None:
    """Wired into the ChallengeBridge in main.py."""
    await notify_admins(t("onboard_challenge_code"))
