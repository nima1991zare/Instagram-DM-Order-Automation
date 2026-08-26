"""Inline keyboards for the admin bot."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.locales import t
from app.models import Order, Product, Thread


def main_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("btn_catalog"), callback_data="menu:catalog")
    kb.button(text=t("btn_orders"), callback_data="ord:list:all")
    kb.button(text=t("btn_convos"), callback_data="cv:list")
    kb.button(text=t("btn_settings"), callback_data="menu:settings")
    kb.button(text=t("btn_system"), callback_data="sys:menu")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def back_kb(target: str = "menu:main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t("btn_back"), callback_data=target)
    ]])


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t("btn_cancel"), callback_data="fsm:cancel")
    ]])


# ---------------------------------------------------------------- catalog
def catalog_menu_kb(products: list[Product]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for p in products[:30]:
        flag = "✅" if p.in_stock else "❌"
        kb.button(text=f"{flag} {p.name}", callback_data=f"cat:view:{p.id}")
    kb.adjust(1)
    kb.row(
        InlineKeyboardButton(text=t("btn_add_product"), callback_data="cat:add"),
        InlineKeyboardButton(text=t("btn_import_excel"), callback_data="cat:import"),
    )
    kb.row(
        InlineKeyboardButton(text=t("btn_get_template"), callback_data="cat:template"),
        InlineKeyboardButton(text=t("btn_back"), callback_data="menu:main"),
    )
    return kb.as_markup()


def product_kb(product: Product) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("btn_edit_price"), callback_data=f"cat:price:{product.id}")
    kb.button(text=t("btn_toggle_stock"), callback_data=f"cat:stock:{product.id}")
    kb.button(text=t("btn_edit_aliases"), callback_data=f"cat:aliases:{product.id}")
    kb.button(text=t("btn_delete"), callback_data=f"cat:del:{product.id}")
    kb.button(text=t("btn_back"), callback_data="menu:catalog")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


# ---------------------------------------------------------------- settings
def settings_kb(ai_enabled: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("btn_edit_greeting"), callback_data="set:greeting")
    kb.button(text=t("btn_edit_shipping"), callback_data="set:shipping")
    kb.button(text=t("btn_edit_fallback"), callback_data="set:fallback")
    kb.button(text=t("btn_edit_hours"), callback_data="set:hours")
    kb.button(text=t("btn_edit_limits"), callback_data="set:limits")
    kb.button(text=t("btn_edit_delays"), callback_data="set:delays")
    kb.button(text=t("btn_toggle_ai", state=t("on") if ai_enabled else t("off")),
              callback_data="set:automation")
    kb.button(text=t("btn_edit_keywords"), callback_data="set:kw")
    kb.button(text=t("btn_back"), callback_data="menu:main")
    kb.adjust(2, 2, 2, 2, 1)
    return kb.as_markup()


def keywords_kb(intents: list[str]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for intent in intents:
        kb.button(text=intent, callback_data=f"kw:{intent}")
    kb.button(text=t("btn_back"), callback_data="menu:settings")
    kb.adjust(2)
    return kb.as_markup()


# ---------------------------------------------------------------- conversations
def threads_kb(threads: list[Thread]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for th in threads[:20]:
        icon = "🧑" if th.state == "human" else "🤖"
        kb.button(text=f"{icon} @{th.ig_username or th.ig_user_id}",
                  callback_data=f"cv:view:{th.id}")
    kb.button(text=t("btn_back"), callback_data="menu:main")
    kb.adjust(1)
    return kb.as_markup()


def thread_kb(thread: Thread) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if thread.state == "human":
        kb.button(text=t("btn_release"), callback_data=f"cv:rel:{thread.id}")
    else:
        kb.button(text=t("btn_takeover"), callback_data=f"cv:take:{thread.id}")
    kb.button(text=t("btn_manual_reply"), callback_data=f"cv:reply:{thread.id}")
    kb.button(text=t("btn_back"), callback_data="cv:list")
    kb.adjust(2, 1)
    return kb.as_markup()


# ---------------------------------------------------------------- orders
def orders_filter_kb(current: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for status in ["all", "new", "approved", "paid", "shipped", "done", "rejected"]:
        label = ("• " if status == current else "") + \
                (status if status == "all" else t(f"status_{status}"))
        kb.button(text=label, callback_data=f"ord:list:{status}")
    kb.button(text=t("btn_export_csv"), callback_data="ord:csv")
    kb.button(text=t("btn_back"), callback_data="menu:main")
    kb.adjust(4, 3, 2)
    return kb.as_markup()


def orders_list_kb(orders: list[Order], current: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for o in orders[:20]:
        kb.button(text=f"#{o.id} — {t('status_' + o.status)}",
                  callback_data=f"ord:view:{o.id}")
    kb.adjust(1)
    filter_kb = orders_filter_kb(current)
    for row in filter_kb.inline_keyboard:
        kb.row(*row)
    return kb.as_markup()


def order_actions_kb(order: Order) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if order.status == "new":
        kb.button(text=t("btn_approve"), callback_data=f"ord:st:{order.id}:approved")
        kb.button(text=t("btn_reject"), callback_data=f"ord:st:{order.id}:rejected")
    if order.status in ("new", "approved"):
        kb.button(text=t("btn_send_payment"), callback_data=f"ord:pay:{order.id}")
    if order.status in ("approved", "paid"):
        kb.button(text=t("btn_mark_shipped"), callback_data=f"ord:st:{order.id}:shipped")
    if order.status == "shipped":
        kb.button(text=t("btn_mark_done"), callback_data=f"ord:st:{order.id}:done")
    kb.button(text=t("btn_back"), callback_data="ord:list:all")
    kb.adjust(2, 1, 1, 1)
    return kb.as_markup()


# ---------------------------------------------------------------- system
def system_kb(paused: bool, has_session: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if paused:
        kb.button(text=t("btn_resume"), callback_data="sys:resume")
    else:
        kb.button(text=t("btn_pause"), callback_data="sys:pause")
    if not has_session:
        kb.button(text=t("btn_onboarding"), callback_data="ob:start")
    else:
        kb.button(text=t("btn_test_message"), callback_data="ob:test")
    kb.button(text=t("btn_back"), callback_data="menu:main")
    kb.adjust(2, 1)
    return kb.as_markup()


def onboarding_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("btn_start_login"), callback_data="ob:login")
    kb.button(text=t("btn_back"), callback_data="sys:menu")
    kb.adjust(1)
    return kb.as_markup()
