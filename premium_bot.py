"""
InstaMind Premium Bot - Yaxshilangan versiya
Ishlatish: pip install aiogram python-dotenv
"""

import asyncio
import json
import logging
import os
from datetime import datetime
from functools import wraps
from typing import Optional

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest

# ========== LOGGING SOZLASH ==========
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler("bot.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("PremiumBot")

# ========== SOZLAMALAR ==========
# .env faylidan yoki environment variable'dan o'qish
BOT_TOKEN: str = os.getenv("BOT_TOKEN", "SIZNING_BOT_TOKENINGIZ")
ADMIN_IDS: list[int] = [
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "5648807599").split(",")
    if x.strip().isdigit()
]
SITE_URL: str = os.getenv("SITE_URL", "https://instamind.uz")

PREMIUM_USERS_FILE = "premium_users.json"
ALL_USERS_FILE     = "all_users.json"
# =====================================

bot = Bot(token=BOT_TOKEN)
dp  = Dispatcher()

# ─────────────────────────────────────
# IN-MEMORY CACHE  (disk I/O minimizatsiya)
# ─────────────────────────────────────
_cache: dict[str, dict] = {}

def _load(file: str) -> dict:
    if file not in _cache:
        if os.path.exists(file):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    _cache[file] = json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                logger.error("Fayl o'qishda xato %s: %s", file, e)
                _cache[file] = {}
        else:
            _cache[file] = {}
    return _cache[file]

def _save(file: str, data: dict) -> None:
    _cache[file] = data
    try:
        tmp = file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, file)          # Atomic write
    except OSError as e:
        logger.error("Fayl yozishda xato %s: %s", file, e)

# ─────────────────────────────────────
# YORDAMCHI FUNKSIYALAR
# ─────────────────────────────────────
def generate_premium_link(user_id: int | str) -> str:
    return f"{SITE_URL}?premium_approved=true&uid={user_id}"

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

def is_premium(user_id: int | str) -> bool:
    return str(user_id) in _load(PREMIUM_USERS_FILE)

def save_user(user_id: int, username: Optional[str], first_name: str) -> None:
    users = _load(ALL_USERS_FILE)
    if str(user_id) not in users:
        users[str(user_id)] = {
            "id":         user_id,
            "username":   username or "NoUsername",
            "first_name": first_name,
            "first_seen": datetime.now().isoformat(),
            "premium":    False,
        }
        _save(ALL_USERS_FILE, users)
        logger.info("Yangi foydalanuvchi: %s (@%s)", user_id, username)

def add_premium(user_id: int | str) -> None:
    uid = str(user_id)
    premium = _load(PREMIUM_USERS_FILE)
    premium[uid] = {"granted_at": datetime.now().isoformat()}
    _save(PREMIUM_USERS_FILE, premium)

    users = _load(ALL_USERS_FILE)
    if uid in users:
        users[uid]["premium"] = True
        _save(ALL_USERS_FILE, users)
    logger.info("Premium berildi: %s", uid)

def remove_premium(user_id: int | str) -> None:
    uid = str(user_id)
    premium = _load(PREMIUM_USERS_FILE)
    if uid in premium:
        del premium[uid]
        _save(PREMIUM_USERS_FILE, premium)

    users = _load(ALL_USERS_FILE)
    if uid in users:
        users[uid]["premium"] = False
        _save(ALL_USERS_FILE, users)
    logger.info("Premium olib tashlandi: %s", uid)

async def safe_send(user_id: int, text: str, **kwargs) -> bool:
    """Xabar yuborishda xatolarni to'g'ri ushlaydigan wrapper."""
    try:
        await bot.send_message(user_id, text, **kwargs)
        return True
    except TelegramForbiddenError:
        logger.warning("Foydalanuvchi botni bloklagan: %s", user_id)
    except TelegramBadRequest as e:
        logger.warning("Bad request %s: %s", user_id, e)
    except Exception as e:
        logger.error("Xabar yuborishda kutilmagan xato %s: %s", user_id, e)
    return False

def admin_only(handler):
    """Faqat adminlar uchun decorator."""
    @wraps(handler)
    async def wrapper(message: types.Message, *args, **kwargs):
        if not is_admin(message.from_user.id):
            await message.answer("❌ Bu buyruq faqat adminlar uchun!")
            logger.warning("Ruxsatsiz urinish: %s", message.from_user.id)
            return
        return await handler(message, *args, **kwargs)
    return wrapper

def parse_uid_arg(message: types.Message) -> Optional[str]:
    """Xabardan foydalanuvchi ID sini ajratib oladi."""
    args = message.text.split()
    if len(args) < 2:
        return None
    uid = args[1]
    return uid if uid.isdigit() else None

# ─────────────────────────────────────
# BUYRUQLAR
# ─────────────────────────────────────
@dp.message(Command("start"))
async def start_cmd(message: types.Message) -> None:
    user    = message.from_user
    save_user(user.id, user.username, user.first_name)

    if is_admin(user.id):
        text = (
            f"👋 Assalomu alaykum, Admin <b>{user.first_name}</b>!\n\n"
            "📌 <b>Admin buyruqlari:</b>\n"
            "  /approve &lt;ID&gt; — Premium berish\n"
            "  /remove &lt;ID&gt;  — Premium olish\n"
            "  /check &lt;ID&gt;   — Status tekshirish\n"
            "  /users           — Foydalanuvchilar ro'yxati\n"
            "  /stats           — Statistika\n"
            "  /broadcast &lt;msg&gt; — Hammaga xabar\n"
        )
    else:
        premium_badge = "⭐ <b>PREMIUM</b>" if is_premium(user.id) else "🎈 Free"
        text = (
            f"👋 Assalomu alaykum, <b>{user.first_name}</b>!\n\n"
            f"Sizning statusingiz: {premium_badge}\n"
            f"🆔 ID: <code>{user.id}</code>\n\n"
            "💎 <b>Premium olish uchun:</b>\n"
            "1️⃣ Saytda <b>Premium</b> tugmasini bosing\n"
            f"2️⃣ To'lov qiling — {SITE_URL}\n"
            "3️⃣ Screenshot yuborib admin bilan bog'laning"
        )

    await message.answer(text, parse_mode="HTML")


@dp.message(Command("approve"))
@admin_only
async def approve_cmd(message: types.Message) -> None:
    uid = parse_uid_arg(message)
    if not uid:
        await message.answer(
            "❌ To'g'ri format:\n<code>/approve 12345678</code>",
            parse_mode="HTML"
        )
        return

    if is_premium(uid):
        await message.answer(f"ℹ️ {uid} allaqachon premium foydalanuvchi.")
        return

    add_premium(uid)
    link = generate_premium_link(uid)

    await message.answer(
        f"✅ Premium berildi!\n\n"
        f"🆔 ID: <code>{uid}</code>\n"
        f"🔗 Link: {link}",
        parse_mode="HTML"
    )

    sent = await safe_send(
        int(uid),
        f"🎉 <b>Tabriklaymiz!</b>\n\n"
        f"✅ Siz PREMIUM foydalanuvchiga aylandingiz!\n"
        f"⭐ Barcha premium funksiyalar faollashdi.\n\n"
        f"🔗 {link}",
        parse_mode="HTML"
    )
    if not sent:
        await message.answer("⚠️ Foydalanuvchiga xabar yetkazib bo'lmadi (bloklaganligi mumkin).")


@dp.message(Command("remove"))
@admin_only
async def remove_cmd(message: types.Message) -> None:
    uid = parse_uid_arg(message)
    if not uid:
        await message.answer(
            "❌ To'g'ri format:\n<code>/remove 12345678</code>",
            parse_mode="HTML"
        )
        return

    if not is_premium(uid):
        await message.answer(f"❌ {uid} premium foydalanuvchi emas.")
        return

    remove_premium(uid)
    await message.answer(f"✅ {uid} ID dan premium olib tashlandi.")

    await safe_send(
        int(uid),
        "❌ Premium statusingiz bekor qilindi.\n\n"
        "Savol bo'lsa admin bilan bog'laning."
    )


@dp.message(Command("check"))
@admin_only
async def check_cmd(message: types.Message) -> None:
    uid = parse_uid_arg(message)
    if not uid:
        await message.answer(
            "❌ To'g'ri format:\n<code>/check 12345678</code>",
            parse_mode="HTML"
        )
        return

    users   = _load(ALL_USERS_FILE)
    premium = _load(PREMIUM_USERS_FILE)
    user    = users.get(uid)

    status = "⭐ Premium" if uid in premium else "🎈 Free"
    if user:
        text = (
            f"👤 <b>Foydalanuvchi ma'lumoti:</b>\n\n"
            f"🆔 ID: <code>{uid}</code>\n"
            f"👤 Ism: {user.get('first_name', '—')}\n"
            f"📛 Username: @{user.get('username', '—')}\n"
            f"📅 Ro'yxatdan o'tgan: {user.get('first_seen', '—')[:10]}\n"
            f"💎 Status: {status}"
        )
        if uid in premium:
            text += f"\n⏰ Premium berilgan: {premium[uid].get('granted_at', '—')[:10]}"
    else:
        text = f"🆔 ID: <code>{uid}</code>\n💎 Status: {status}\n⚠️ Bot tarixida topilmadi."

    await message.answer(text, parse_mode="HTML")


@dp.message(Command("users"))
@admin_only
async def users_cmd(message: types.Message) -> None:
    users   = _load(ALL_USERS_FILE)
    premium = _load(PREMIUM_USERS_FILE)

    if not users:
        await message.answer("📭 Hali foydalanuvchi yo'q.")
        return

    lines = []
    for uid, data in users.items():
        mark = "⭐" if uid in premium else "🔵"
        uname = data.get("username", "—")
        fname = data.get("first_name", "—")
        lines.append(f"{mark} <code>{uid}</code> | @{uname} | {fname}")

    total      = len(lines)
    shown      = lines[:30]
    remainder  = total - len(shown)

    text = f"📊 Jami: <b>{total}</b> ta foydalanuvchi\n\n" + "\n".join(shown)
    if remainder > 0:
        text += f"\n\n<i>... va yana {remainder} ta</i>"

    await message.answer(text, parse_mode="HTML")


@dp.message(Command("stats"))
@admin_only
async def stats_cmd(message: types.Message) -> None:
    users         = _load(ALL_USERS_FILE)
    premium_users = _load(PREMIUM_USERS_FILE)

    total    = len(users)
    premium  = len(premium_users)
    free     = total - premium
    pct      = round(premium / total * 100, 1) if total else 0

    await message.answer(
        "📊 <b>STATISTIKA</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{total}</b>\n"
        f"⭐ Premium: <b>{premium}</b>\n"
        f"🎈 Free: <b>{free}</b>\n"
        f"📈 Premium ulushi: <b>{pct}%</b>\n\n"
        f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        parse_mode="HTML"
    )


@dp.message(Command("broadcast"))
@admin_only
async def broadcast_cmd(message: types.Message) -> None:
    text = message.text.partition(" ")[2].strip()
    if not text:
        await message.answer("❌ Format:\n<code>/broadcast Xabar matni</code>", parse_mode="HTML")
        return

    users   = _load(ALL_USERS_FILE)
    sent    = 0
    failed  = 0

    status_msg = await message.answer("📤 Xabar yuborilmoqda...")

    for uid in users:
        ok = await safe_send(int(uid), text)
        if ok:
            sent += 1
        else:
            failed += 1
        await asyncio.sleep(0.05)   # Telegram flood limit

    await status_msg.edit_text(
        f"✅ Broadcast tugadi!\n\n"
        f"📤 Yuborildi: {sent}\n"
        f"❌ Yuborilmadi: {failed}"
    )


@dp.message(Command("help"))
async def help_cmd(message: types.Message) -> None:
    if is_admin(message.from_user.id):
        text = (
            "📚 <b>Admin buyruqlari:</b>\n\n"
            "/approve &lt;ID&gt;    — Premium berish\n"
            "/remove &lt;ID&gt;     — Premium olish\n"
            "/check &lt;ID&gt;      — Status tekshirish\n"
            "/users             — Foydalanuvchilar\n"
            "/stats             — Statistika\n"
            "/broadcast &lt;msg&gt; — Ommaviy xabar\n"
            "/start             — Bosh menyu"
        )
    else:
        text = (
            "📚 <b>Buyruqlar:</b>\n\n"
            "/start — Bosh menyu va status\n"
            "/help  — Yordam\n\n"
            "💎 Premium olish uchun /start ni bosing."
        )
    await message.answer(text, parse_mode="HTML")


@dp.message()
async def echo(message: types.Message) -> None:
    await message.answer(
        "❓ Noma'lum buyruq.\n"
        "Yordam uchun /help yozing."
    )


# ─────────────────────────────────────
# ISHGA TUSHIRISH
# ─────────────────────────────────────
async def main() -> None:
    logger.info("=" * 45)
    logger.info("  🤖  InstaMind Premium Bot ISHGA TUSHDI")
    logger.info("=" * 45)
    logger.info("Admin ID(lar): %s", ADMIN_IDS)
    logger.info("Sayt: %s", SITE_URL)
    logger.info("-" * 45)

    # Ilovani tozalash uchun webhook o'chirish
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
