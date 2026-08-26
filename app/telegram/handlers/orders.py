"""Order management: list/filter, status transitions, payment link, CSV export."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery
from sqlalchemy import select

from app.db import db_session
from app.locales import t
from app.models import ORDER_STATUSES, Order, Thread
from app.services.orders.service import export_csv, order_card_text, set_status
from app.telegram.keyboards import order_actions_kb, orders_list_kb

router = Router(name="orders")


@router.callback_query(F.data.startswith("ord:list:"))
async def cb_list(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    status = callback.data.split(":")[2]
    async with db_session() as session:
        query = select(Order).order_by(Order.id.desc()).limit(20)
        if status != "all":
            query = query.where(Order.status == status)
        orders = list((await session.execute(query)).scalars())
    label = status if status == "all" else t(f"status_{status}")
    text = t("orders_menu", filter=label)
    if not orders:
        text += "\n" + t("no_orders")
    await callback.message.edit_text(text, reply_markup=orders_list_kb(orders, status))
    await callback.answer()


async def _show_order(target, order_id: int) -> None:
    async with db_session() as session:
        order = await session.get(Order, order_id)
        thread = await session.get(Thread, order.thread_id) if order else None
    if order is None or thread is None:
        return
    await target.edit_text(order_card_text(order, thread),
                           reply_markup=order_actions_kb(order))


@router.callback_query(F.data.startswith("ord:view:"))
async def cb_view(callback: CallbackQuery) -> None:
    await _show_order(callback.message, int(callback.data.split(":")[2]))
    await callback.answer()


@router.callback_query(F.data.startswith("ord:st:"))
async def cb_set_status(callback: CallbackQuery) -> None:
    _, _, order_id_raw, status = callback.data.split(":")
    order_id = int(order_id_raw)
    if status not in ORDER_STATUSES:
        await callback.answer()
        return
    order = await set_status(order_id, status)
    if order is None:
        await callback.answer()
        return
    await callback.answer(t("order_status_changed", id=order_id, status=t(f"status_{status}")))
    try:
        await _show_order(callback.message, order_id)
    except Exception:  # message may be a notification card without edit rights
        pass


@router.callback_query(F.data.startswith("ord:pay:"))
async def cb_send_payment(callback: CallbackQuery) -> None:
    from app.config import settings
    from app.services.payments.service import send_payment_link

    order_id = int(callback.data.split(":")[2])
    if not settings.zarinpal_configured:
        await callback.answer(t("payment_not_configured"), show_alert=True)
        return
    try:
        await send_payment_link(order_id)
        await callback.answer(t("payment_link_sent"), show_alert=True)
    except Exception as exc:  # noqa: BLE001
        await callback.answer(t("payment_link_failed", error=str(exc)[:150]), show_alert=True)


@router.callback_query(F.data == "ord:csv")
async def cb_export(callback: CallbackQuery) -> None:
    content = await export_csv()
    await callback.message.answer_document(
        BufferedInputFile(content, filename="orders.csv"))
    await callback.answer()
