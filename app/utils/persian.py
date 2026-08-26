"""Persian text helpers: normalization for matching, formatting for output.

Output convention: Persian digits, U+066C (٬) thousands separator, «تومان».
"""
from __future__ import annotations

import re

_FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
_EN_DIGITS = "0123456789"

_TO_EN = str.maketrans(_FA_DIGITS + _AR_DIGITS, _EN_DIGITS * 2)
_TO_FA = str.maketrans(_EN_DIGITS, _FA_DIGITS)

# Arabic -> Persian letter unification + junk removal
_CHAR_MAP = str.maketrans({
    "ي": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه", "ؤ": "و", "إ": "ا", "أ": "ا", "آ": "ا",
    "\u0640": None,  # tatweel
    "\u200c": " ",   # ZWNJ -> space for matching
})
_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670]")
_MULTISPACE = re.compile(r"\s+")

# Persian number words (order flow quantity parsing)
_NUM_WORDS = {
    "یک": 1, "یه": 1, "یکی": 1, "دو": 2, "دوتا": 2, "سه": 3, "سهتا": 3, "چهار": 4,
    "پنج": 5, "شش": 6, "شیش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10,
}

IRAN_MOBILE_RE = re.compile(r"^(?:\+?98|0)?9\d{9}$")


def digits_to_en(text: str) -> str:
    return text.translate(_TO_EN)


def digits_to_fa(text: str) -> str:
    return text.translate(_TO_FA)


def normalize(text: str) -> str:
    """Normalize Persian text for matching (NOT for display)."""
    text = (text or "").strip().translate(_CHAR_MAP)
    text = _DIACRITICS.sub("", text)
    text = digits_to_en(text)
    text = _MULTISPACE.sub(" ", text)
    return text.lower()


def format_toman(amount: int) -> str:
    """1250000 -> '۱٬۲۵۰٬۰۰۰ تومان'"""
    formatted = f"{int(amount):,}".replace(",", "\u066c")
    return f"{digits_to_fa(formatted)} تومان"


def format_number(n: int) -> str:
    return digits_to_fa(str(int(n)))


def parse_quantity(text: str) -> int | None:
    """Extract a quantity from a customer message. Returns None if not found."""
    norm = normalize(text)
    m = re.search(r"\d+", norm)
    if m:
        qty = int(m.group())
        return qty if 1 <= qty <= 1000 else None
    for word, value in _NUM_WORDS.items():
        if re.search(rf"(?<!\S){re.escape(word)}(?!\S)", norm):
            return value
    return None


def parse_phone(text: str) -> str | None:
    """Validate & normalize an Iranian mobile number -> '09xxxxxxxxx' or None."""
    raw = re.sub(r"[\s\-().]", "", digits_to_en(text))
    if not IRAN_MOBILE_RE.match(raw):
        return None
    tail = raw[-10:]  # 9xxxxxxxxx
    return "0" + tail
