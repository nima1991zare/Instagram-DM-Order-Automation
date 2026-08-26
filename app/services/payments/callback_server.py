"""Minimal aiohttp server for gateway redirect callbacks.

Started only when a payment gateway is configured. Expose it publicly via a
reverse proxy at CALLBACK_BASE_URL.
"""
from __future__ import annotations

from aiohttp import web
from loguru import logger

from app.config import settings

_OK_HTML = """<!doctype html><html dir="rtl" lang="fa"><meta charset="utf-8">
<body style="font-family:sans-serif;text-align:center;padding-top:4em">
<h2>پرداخت با موفقیت انجام شد ✅</h2><p>می‌توانید به دایرکت اینستاگرام برگردید.</p></body></html>"""

_FAIL_HTML = """<!doctype html><html dir="rtl" lang="fa"><meta charset="utf-8">
<body style="font-family:sans-serif;text-align:center;padding-top:4em">
<h2>پرداخت ناموفق بود ❌</h2><p>در صورت کسر وجه، مبلغ تا ۷۲ ساعت بازگردانده می‌شود.</p></body></html>"""


async def _zarinpal_callback(request: web.Request) -> web.Response:
    from app.services.payments.service import handle_callback

    authority = request.query.get("Authority", "")
    status = request.query.get("Status", "NOK")
    ok = False
    if authority:
        try:
            ok = await handle_callback(authority, status)
        except Exception as exc:  # noqa: BLE001
            logger.error("Payment callback error: {}", exc)
    return web.Response(text=_OK_HTML if ok else _FAIL_HTML, content_type="text/html")


async def start_callback_server() -> web.AppRunner | None:
    if not settings.zarinpal_configured:
        return None
    app = web.Application()
    app.router.add_get("/payments/zarinpal/callback", _zarinpal_callback)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", settings.callback_port)
    await site.start()
    logger.info("Payment callback server listening on :{}", settings.callback_port)
    return runner
