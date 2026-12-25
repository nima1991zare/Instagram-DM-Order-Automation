# Instagram DM Order Automation (Persian-first) / اتومیشن دایرکت اینستاگرام برای فروشگاه‌ها

Auto-answer Instagram DMs (price / stock / shipping), capture orders into a
structured pipeline, and manage everything from a Telegram admin bot — built
for Iranian Instagram sellers with first-class Persian output.

---

## ⚠️ HONEST DISCLAIMER — READ FIRST / سلب مسئولیت مهم

**English:** This project uses `instagrapi`, an **unofficial private-API
client**. Automating a personal/business Instagram account this way **violates
Instagram's Terms of Service** and carries a real risk of account restriction,
challenge loops, or permanent ban. The safety systems in this project
(reply-only behavior, human-like delays, hard rate limits, kill switch,
challenge auto-pause) **reduce this risk but cannot eliminate it**. Use a
dedicated account, keep expectations realistic, and never run it on an account
you cannot afford to lose.

**فارسی:** این پروژه از کتابخانه غیررسمی `instagrapi` استفاده می‌کند که با
**API خصوصی اینستاگرام** کار می‌کند. این کار **خلاف قوانین اینستاگرام** است و
ریسک واقعیِ محدودیت، چالش‌های امنیتی پیاپی یا مسدود شدن دائمی اکانت را دارد.
سیستم‌های ایمنی این پروژه (فقط-پاسخ، تاخیرهای انسانی، سقف سخت‌گیرانه ارسال،
کلید قطع فوری، توقف خودکار هنگام چالش) **ریسک را کم می‌کنند اما صفر نمی‌کنند**.
از اکانتی استفاده کنید که از دست رفتنش قابل تحمل باشد.

---

## What it does / چه می‌کند

- Customer DMs the shop → deterministic keyword intent detection → instant
  natural-Persian reply from the catalog.
- Guided order capture: product → quantity → name → phone → address → confirm.
- Seller gets a Telegram card per order: **Approve / Reject / Send payment link
  (Zarinpal)**; statuses `new → approved → paid → shipped → done / rejected`
  with automatic customer DM updates.
- Live takeover: one button silences the bot on any thread; Release resumes it.
- Kill switch: `/pause` stops all Instagram activity instantly. Auto-pause on
  `challenge_required`, `feedback_required`, login errors, or 3 consecutive
  API failures — with a step-by-step recovery guide sent to your Telegram.

### Safety engineering (the core of the product)

| Mechanism | Default |
|---|---|
| Reply-only (never initiates, follows, likes, mass-messages) | always |
| Random reply delay + typing time | 20–90s + length-proportional |
| Randomized polling interval | 60–120s |
| Hard rate limits (token bucket, DB-backed across restarts) | 30/hour, 200/day |
| Business hours (silent outside) | 09:00–21:00 |
| Persistent session + device settings (no re-login per poll) | always |
| Proxy support (http/socks5) | `.env` |
| DRY_RUN (log replies, send nothing) | **on** by default |

---

## 30-minute setup / راه‌اندازی ۳۰ دقیقه‌ای

### 0. Prerequisites / پیش‌نیازها
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- Your numeric Telegram ID (ask [@userinfobot](https://t.me/userinfobot))
- Instagram shop account credentials
- **Strongly recommended:** a residential or mobile proxy **in the seller's
  country (Iran)**. Datacenter IPs from foreign countries are the #1 cause of
  challenges. / پروکسی خانگی یا موبایل داخل ایران به‌شدت توصیه می‌شود؛ IP
  دیتاسنتر خارجی عامل اصلی چالش‌هاست.

### 1. Configure / پیکربندی
```bash
cp .env.example .env
# edit .env: IG_USERNAME, IG_PASSWORD, PROXY_URL, BOT_TOKEN, ADMIN_IDS
# keep DRY_RUN=true for now!
```

### 2. Run with Docker / اجرا با داکر
```bash
docker compose up -d --build
docker compose logs -f
```

Or locally / یا به‌صورت محلی:
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.seed          # 3 demo products + default settings
python -m scripts.make_template # generates catalog_template.xlsx
python main.py
```

### 3. Onboard / راه‌اندازی اولیه
1. Open your Telegram bot, send `/start`.
2. Go to **🖥 سیستم → 🚀 راه‌اندازی → 🔐 ورود به اینستاگرام**.
3. If Instagram sends a challenge code (email/SMS), just type it into the
   Telegram chat — the wizard handles it.
4. Import your catalog: **🛍 کاتالوگ → 📄 دریافت قالب اکسل**, fill it, then
   **📥 ایمپورت اکسل**.
5. Send **✉️ پیام تست به خودم** to verify the pipe.

### 4. Test safely, then go live / تست امن و شروع
- With `DRY_RUN=true`, DM your shop from another account and watch the logs:
  every intended reply is logged but **nothing is sent**.
- Happy? Set `DRY_RUN=false` in `.env` and restart. Start with low limits
  (defaults are sane) and business hours enabled.

---

## Challenge recovery playbook / راهنمای عبور از چالش

When the system detects `challenge_required` / `feedback_required` it pauses
**everything** and alerts you on Telegram. Then:

1. **Log in with the official Instagram app** from the usual network/proxy.
2. Approve the verification (code / "This was me").
3. **Do nothing for 24–48 hours.** No bot, no manual mass activity. Patience
   here is what saves accounts.
4. Press **System → Resume** in the Telegram panel.
5. Challenged again? Change to a cleaner residential/mobile proxy, wait 72h,
   lower `MAX_REPLIES_PER_HOUR`, and shorten business hours.
6. **Never** retry logins in a loop — the system intentionally refuses to.

نکته: اگر «feedback_required» گرفتید یعنی اینستاگرام رفتار را هرزنامه تشخیص
داده؛ حتماً سقف‌ها را کمتر و تاخیرها را بیشتر کنید.

---

## Architecture / معماری

```
main.py                     entrypoint, graceful shutdown
app/
  config.py                 pydantic-settings (.env)
  db.py, models/            SQLAlchemy 2.0 async — SQLite (Postgres-ready)
  instagram/
    session.py              persistent session, device settings, proxy, challenge bridge
    client.py               ONE serialized worker + timeouts + kill-switch classification
    safety.py               rate limits, business hours, human delays, pause state
    sender.py               single choke-point for outbound DMs (+ outbox queue)
    poller.py               unread threads -> pipeline (idempotent by IG message id)
  services/
    intent/                 deterministic keyword classifier and detector
    catalog/                fuzzy matcher (rapidfuzz), CRUD, xlsx import
    orders/                 state machine + persistence/status/CSV
    payments/               gateway ABC, zarinpal.py, aiohttp callback server
    pipeline.py, replies.py the message-handling engine
  telegram/                 aiogram v3 admin bot (fa/en), FSM flows
  jobs/                     APScheduler: randomized polling, daily summary
  locales/fa.py, en.py      all strings; Persian reviewed for natural tone
scripts/seed.py             3 demo products
scripts/make_template.py    catalog_template.xlsx generator
```

**Swap the payment gateway:** implement `PaymentGateway` in
`app/services/payments/base.py` (e.g. IDPay or manual card-to-card) and return
it from `get_gateway()` — order logic never touches gateway details.

**Postgres:** set `DB_URL=postgresql+asyncpg://user:pass@host/db` and add
`asyncpg` to requirements. No code changes needed.

---

## Admin bot map / نقشه ربات مدیریت

| Section | Capabilities |
|---|---|
| 🛍 کاتالوگ | add/edit/delete products, aliases, photos, Excel import/template |
| 📦 سفارش‌ها | filter by status, approve/reject, payment link, shipped/done, CSV export |
| 💬 گفتگوها | transcripts with intents, take over / release, manual replies |
| ⚙️ تنظیمات | greeting/shipping/handoff texts, hours, limits, delays, intent keywords |
| 🖥 سیستم | pause/resume, usage vs limits, session status, onboarding, self-test |

Commands: `/start` `/status` `/pause` `/resume` `/cancel`

---

## Scope guard / محدوده

This project deliberately does **not** and will not include mass DM, follow/
unfollow automation, follower scraping, or multi-account farming. Those
features multiply ban risk and legal exposure — requests for them are out of
scope. No web dashboard in v1; Telegram-only admin keeps the attack surface and
scope tight.

---

### Built by Nima Zare

**Nima Zare** — Full-Stack Developer & Product Builder · Shiraz, Iran · remote worldwide

- Portfolio: [nimabuild.podu.dev](https://nimabuild.podu.dev/)
- GitHub: [@nima1991zare](https://github.com/nima1991zare)
- LinkedIn: [nima-zare-dev](https://www.linkedin.com/in/nima-zare-dev/)
- Email: nima1991zare@gmail.com
