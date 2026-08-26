"""Keyword/regex intent fallback — the zero-automation mode.

Defaults cover Persian, common slang and Finglish (Persian in Latin letters).
The seller can override any intent's keyword list from the Telegram admin bot;
overrides are stored in shop_settings.intent_keywords.
"""
from __future__ import annotations

import re

from app.utils.persian import normalize

INTENTS = ["order_start", "human_request", "price", "stock", "shipping", "greeting"]

# priority order when several intents match a single message
_PRIORITY = ["human_request", "order_start", "price", "stock", "shipping", "greeting"]

DEFAULT_KEYWORDS: dict[str, list[str]] = {
    "price": [
        "قیمت", "چنده", "چند است", "چقدره", "چقدر", "هزینه", "تومن", "تومان", "قیمتش",
        "چند میشه", "چند در میاد", "فی", "قیمتا", "پرایس",
        "gheymat", "gheimat", "chande", "chand mishe", "price", "cost", "how much",
    ],
    "stock": [
        "موجوده", "موجود", "موجودی", "دارید", "داری", "هست هنوز", "مونده", "ته کشیده",
        "تموم شده", "سایز", "رنگ دارید", "رنگبندی", "رنگ بندی",
        "mojood", "mojude", "darid", "dari", "stock", "available", "size",
    ],
    "shipping": [
        "ارسال", "پست", "تحویل", "کرایه", "باربری", "تیپاکس", "پیک", "چند روزه میرسه",
        "کی میرسه", "هزینه ارسال", "ارسال رایگان", "شهرستان",
        "ersal", "post", "peyk", "tipax", "shipping", "delivery", "send",
    ],
    "order_start": [
        "سفارش", "میخوام بخرم", "می خوام بخرم", "بخرم", "خرید", "ثبت سفارش", "میخرم",
        "چطوری بخرم", "چجوری سفارش بدم", "سفارش میدم", "فاکتور کن",
        "sefaresh", "kharid", "mikham bekharam", "bekharam", "buy", "order",
    ],
    "human_request": [
        "پشتیبانی", "ادمین", "مسئول", "اپراتور", "انسان", "خود فروشنده", "مدیر",
        "با یه نفر صحبت", "ربات نباش", "جواب واقعی",
        "admin", "operator", "poshtibani", "support", "human",
    ],
    "greeting": [
        "سلام", "درود", "خسته نباشید", "صبح بخیر", "عصر بخیر", "شب بخیر", "وقت بخیر",
        "salam", "salaam", "dorood", "hi", "hello", "hey",
    ],
}


def merged_keywords(overrides: dict | None) -> dict[str, list[str]]:
    table = {k: list(v) for k, v in DEFAULT_KEYWORDS.items()}
    for intent, words in (overrides or {}).items():
        if intent in table and isinstance(words, list) and words:
            table[intent] = [str(w) for w in words]
    return table


def detect(text: str, overrides: dict | None = None) -> tuple[str, float]:
    """Return (intent, confidence). ('other', 0.0) when nothing matches."""
    norm = normalize(text)
    if not norm:
        return "other", 0.0

    table = merged_keywords(overrides)
    matched: dict[str, int] = {}
    for intent, words in table.items():
        hits = 0
        for word in words:
            w = normalize(word)
            if not w:
                continue
            # word-boundary-ish match that works for Persian and Latin
            if re.search(rf"(?<![\w\u0600-\u06FF]){re.escape(w)}(?![\w\u0600-\u06FF])", norm) \
                    or (len(w) >= 4 and w in norm):
                hits += 1
        if hits:
            matched[intent] = hits

    if not matched:
        return "other", 0.0
    if len(matched) == 1:
        intent = next(iter(matched))
        return intent, 0.9
    # multiple intents in one message -> pick by priority, lower confidence
    for intent in _PRIORITY:
        if intent in matched:
            return intent, 0.75
    return "other", 0.0
