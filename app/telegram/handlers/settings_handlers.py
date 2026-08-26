"""Shop settings: texts, business hours, rate limits, delays, automation toggle, keywords."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.db import db_session
from app.instagram.safety import parse_business_hours
from app.locales import t
from app.models import ShopSettings
from app.runtime import runtime
from app.services.intent.keywords import INTENTS, merged_keywords
from app.telegram.keyboards import cancel_kb, keywords_kb, settings_kb
from app.telegram.states import EditSetting
from app.utils.persian import digits_to_en

router = Router(name="settings")

_TEXT_FIELDS = {"greeting": "greeting_text", "shipping": "shipping_text",
                "fallback": "fallback_text"}


async def _show_settings(target, edit: bool = True) -> None:
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
    text = t("settings_menu",
             hours=cfg.business_hours or "24/7",
             automation=t("on") if cfg.ai_enabled else t("off"),
             dmin=cfg.reply_delay_min, dmax=cfg.reply_delay_max,
             per_hour=cfg.max_replies_per_hour, per_day=cfg.max_replies_per_day,
             pending=t("on") if cfg.handle_message_requests else t("off"))
    kb = settings_kb(cfg.ai_enabled)
    if edit:
        await target.edit_text(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


@router.callback_query(F.data == "menu:settings")
async def cb_settings(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _show_settings(callback.message)
    await callback.answer()


# ---------------------------------------------------------------- text fields
@router.callback_query(F.data.in_({"set:greeting", "set:shipping", "set:fallback"}))
async def cb_edit_text(callback: CallbackQuery, state: FSMContext) -> None:
    field = _TEXT_FIELDS[callback.data.split(":")[1]]
    await state.set_state(EditSetting.text_value)
    await state.update_data(field=field)
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
    current = getattr(cfg, field) or "-"
    await callback.message.answer(f"{current}\n\n{t('edit_text_prompt')}",
                                  reply_markup=cancel_kb())
    await callback.answer()


@router.message(EditSetting.text_value, F.text)
async def save_text(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        setattr(cfg, data["field"], message.text.strip())
    await message.answer(t("saved"))
    await _show_settings(message, edit=False)


# ---------------------------------------------------------------- business hours
@router.callback_query(F.data == "set:hours")
async def cb_hours(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditSetting.hours)
    await callback.message.answer(t("edit_hours_prompt"), reply_markup=cancel_kb())
    await callback.answer()


@router.message(EditSetting.hours, F.text)
async def save_hours(message: Message, state: FSMContext) -> None:
    raw = digits_to_en(message.text.strip())
    if raw == "-":
        raw = ""
    elif parse_business_hours(raw) is None:
        await message.answer(t("edit_hours_invalid"))
        return
    await state.clear()
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        cfg.business_hours = raw
    await message.answer(t("saved"))
    await _show_settings(message, edit=False)


# ---------------------------------------------------------------- limits & delays
@router.callback_query(F.data == "set:limits")
async def cb_limits(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditSetting.limits)
    await callback.message.answer(t("edit_limits_prompt"), reply_markup=cancel_kb())
    await callback.answer()


@router.message(EditSetting.limits, F.text)
async def save_limits(message: Message, state: FSMContext) -> None:
    parts = digits_to_en(message.text).split()
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        await message.answer(t("edit_numbers_invalid"))
        return
    per_hour, per_day = int(parts[0]), int(parts[1])
    await state.clear()
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        cfg.max_replies_per_hour = per_hour
        cfg.max_replies_per_day = per_day
    if runtime.limiter:
        runtime.limiter.configure(per_hour, per_day)
    await message.answer(t("saved"))
    await _show_settings(message, edit=False)


@router.callback_query(F.data == "set:delays")
async def cb_delays(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditSetting.delays)
    await callback.message.answer(t("edit_delays_prompt"), reply_markup=cancel_kb())
    await callback.answer()


@router.message(EditSetting.delays, F.text)
async def save_delays(message: Message, state: FSMContext) -> None:
    parts = digits_to_en(message.text).split()
    if len(parts) != 2 or not all(p.isdigit() for p in parts) or int(parts[0]) > int(parts[1]):
        await message.answer(t("edit_numbers_invalid"))
        return
    await state.clear()
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        cfg.reply_delay_min = int(parts[0])
        cfg.reply_delay_max = int(parts[1])
    await message.answer(t("saved"))
    await _show_settings(message, edit=False)


# ---------------------------------------------------------------- automation toggle
@router.callback_query(F.data == "set:automation")
async def cb_toggle_ai(callback: CallbackQuery) -> None:
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        cfg.ai_enabled = not cfg.ai_enabled
    await callback.answer(t("saved"))
    await _show_settings(callback.message)


# ---------------------------------------------------------------- intent keywords
@router.callback_query(F.data == "set:kw")
async def cb_keywords(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(t("keywords_menu"), reply_markup=keywords_kb(INTENTS))
    await callback.answer()


@router.callback_query(F.data.startswith("kw:"))
async def cb_keyword_intent(callback: CallbackQuery, state: FSMContext) -> None:
    intent = callback.data.split(":")[1]
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
    words = merged_keywords(cfg.intent_keywords).get(intent, [])
    await state.set_state(EditSetting.keywords)
    await state.update_data(intent=intent)
    await callback.message.answer(
        t("keywords_show", intent=intent, words=", ".join(words)),
        reply_markup=cancel_kb())
    await callback.answer()


@router.message(EditSetting.keywords, F.text)
async def save_keywords(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    intent = data["intent"]
    async with db_session() as session:
        cfg = await session.get(ShopSettings, 1)
        overrides = dict(cfg.intent_keywords or {})
        if message.text.strip() == "-":
            overrides.pop(intent, None)  # reset to defaults
        else:
            overrides[intent] = [w.strip() for w in
                                 message.text.replace("،", ",").split(",") if w.strip()]
        cfg.intent_keywords = overrides
    await message.answer(t("saved"))
    await _show_settings(message, edit=False)
