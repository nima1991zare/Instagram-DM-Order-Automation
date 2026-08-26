"""Main menu + global FSM cancel."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.locales import t
from app.runtime import runtime
from app.telegram.keyboards import main_menu_kb

router = Router(name="menu")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = t("main_menu")
    sm = runtime.session_manager
    if sm is not None and not sm.has_session_file():
        text += "\n\n" + t("session_missing")
    await message.answer(text, reply_markup=main_menu_kb())


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(t("cancelled"), reply_markup=main_menu_kb())


@router.callback_query(F.data == "fsm:cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer(t("cancelled"), reply_markup=main_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "menu:main")
async def cb_main_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(t("main_menu"), reply_markup=main_menu_kb())
    await callback.answer()
