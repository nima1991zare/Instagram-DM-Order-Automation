"""Tiny i18n layer. Admin bot honors DEFAULT_LANG; customer replies are always Persian."""
from __future__ import annotations

from app.config import settings
from app.locales import en, fa

_LANGS = {"fa": fa.STRINGS, "en": en.STRINGS}


def t(key: str, lang: str | None = None, **kwargs) -> str:
    lang = lang or settings.default_lang
    table = _LANGS.get(lang, _LANGS["fa"])
    template = table.get(key) or _LANGS["fa"].get(key) or key
    try:
        return template.format(**kwargs) if kwargs else template
    except (KeyError, IndexError):
        return template


def tc(key: str, **kwargs) -> str:
    """Customer-facing strings: always Persian, regardless of admin language."""
    return t(key, lang="fa", **kwargs)
