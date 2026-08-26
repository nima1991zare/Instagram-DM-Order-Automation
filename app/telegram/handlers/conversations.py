"""Conversation management: list, transcript, take over / release, manual reply."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.db import db_session
from app.locales import t
from app.models import Message as DBMessage
from app.models import Thread
from app.telegram.keyboards import cancel_kb, thread_kb, threads_kb
from app.telegram.states import ManualReply

from sqlalchemy import select

router = Router(name="conversations")


@router.callback_query(F.data == "cv:list")
async def cb_list(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    async with db_session() as session:
        threads = list((await session.execute(
            select(Thread).order_by(Thread.last_msg_at.desc()).limit(20)
        )).scalars())
    if not threads:
        await callback.message.edit_text(t("no_threads"), reply_markup=threads_kb([]))
    else:
        await callback.message.edit_text(t("convos_menu"), reply_markup=threads_kb(threads))
    await callback.answer()


async def _transcript(thread_id: int, limit: int = 15) -> str:
    async with db_session() as session:
        rows = list((await session.execute(
            select(DBMessage).where(DBMessage.thread_id == thread_id)
            .order_by(DBMessage.ts.desc()).limit(limit)
        )).scalars())
    lines = []
    for m in reversed(rows):
        if m.direction == "in":
            icon = t("transcript_in")
            meta = f" [{m.intent} {m.confidence:.1f}]" if m.intent else ""
        else:
            icon = t("transcript_out_auto") if m.auto else t("transcript_out_manual")
            meta = ""
        lines.append(f"{icon}{meta} {m.text[:300]}")
    return "\n".join(lines) or "—"


async def _show_thread(target, thread_id: int, edit: bool = True) -> None:
    async with db_session() as session:
        thread = await session.get(Thread, thread_id)
    if thread is None:
        return
    header = t("convo_header",
               username=thread.ig_username or thread.ig_user_id,
               state=t("state_human") if thread.state == "human" else t("state_auto"))
    text = header + "\n\n" + await _transcript(thread_id)
    kb = thread_kb(thread)
    if edit:
        await target.edit_text(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("cv:view:"))
async def cb_view(callback: CallbackQuery) -> None:
    await _show_thread(callback.message, int(callback.data.split(":")[2]))
    await callback.answer()


@router.callback_query(F.data.startswith("cv:take:"))
async def cb_takeover(callback: CallbackQuery) -> None:
    thread_id = int(callback.data.split(":")[2])
    async with db_session() as session:
        thread = await session.get(Thread, thread_id)
        if thread:
            thread.state = "human"
    await callback.answer(t("takeover_done"), show_alert=True)
    await _show_thread(callback.message, thread_id)


@router.callback_query(F.data.startswith("cv:rel:"))
async def cb_release(callback: CallbackQuery) -> None:
    thread_id = int(callback.data.split(":")[2])
    async with db_session() as session:
        thread = await session.get(Thread, thread_id)
        if thread:
            thread.state = "auto"
            thread.human_notified = False  # allow handoff message again in future
    await callback.answer(t("release_done"), show_alert=True)
    await _show_thread(callback.message, thread_id)


@router.callback_query(F.data.startswith("cv:reply:"))
async def cb_manual_reply(callback: CallbackQuery, state: FSMContext) -> None:
    thread_id = int(callback.data.split(":")[2])
    async with db_session() as session:
        thread = await session.get(Thread, thread_id)
    if thread is None:
        await callback.answer()
        return
    await state.set_state(ManualReply.text)
    await state.update_data(thread_id=thread_id)
    await callback.message.answer(
        t("manual_reply_prompt", username=thread.ig_username or thread.ig_user_id),
        reply_markup=cancel_kb())
    await callback.answer()


@router.message(ManualReply.text, F.text)
async def send_manual_reply(message: Message, state: FSMContext) -> None:
    from app.instagram.client import IGPausedError
    from app.instagram.sender import send_dm

    data = await state.get_data()
    await state.clear()
    async with db_session() as session:
        thread = await session.get(Thread, data["thread_id"])
    if thread is None:
        return
    try:
        result = await send_dm(thread, message.text, human_like=False, auto=False)
    except IGPausedError as exc:
        await message.answer(t("ig_paused", reason=str(exc)))
        return
    await message.answer(t("manual_reply_sent") if result == "sent"
                         else t("manual_reply_queued"))
    await _show_thread(message, data["thread_id"], edit=False)
