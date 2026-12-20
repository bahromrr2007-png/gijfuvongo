import asyncio, html, logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramUnauthorizedError
from aiogram.filters import Command, CommandStart
from aiogram.types import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, MenuButtonWebApp,
                           Message, ReplyKeyboardMarkup, ReplyKeyboardRemove, WebAppInfo)
from sqlalchemy import select

from . import config as C
from .db import Courier, Customer, Order, Partner, Session
from .services import money, period_orders, summarize

log = logging.getLogger("bots")
REG: dict[str, Bot] = {}
TASKS: set[asyncio.Task] = set()
PATH = {"user": "/app/user", "partner": "/app/partner", "admin": "/app/admin", "courier": "/app/courier"}
BTN = {"user": "🍽 Buyurtma berish", "partner": "📊 Hamkor paneli", "admin": "🛠 Boshqaruv paneli", "courier": "🛵 Kuryer paneli"}
MENU = {"user": "🍽 Buyurtma", "partner": "📊 Panel", "admin": "🛠 Admin", "courier": "🛵 Kuryer"}
DESC = {
    "user": "🍽 G'ijduvon Go. Restoran, market va dorixonalardan tez yetkazib berish 🛵",
    "partner": "🏪 G'ijduvon Go hamkorlari uchun: buyurtmalar, menyu va hisobot 📊",
    "admin": "🛠 G'ijduvon Go boshqaruvi: buyurtmalar, hamkorlar, kuryerlar, tariflar.",
    "courier": "🛵 G'ijduvon Go kuryerlari uchun: buyurtmalarni yetkazib berish 📦",
}
CMDS = {
    "user": [BotCommand(command="start", description="🚀 Boshlash"), BotCommand(command="id", description="🆔 Telegram ID")],
    "partner": [BotCommand(command="start", description="📊 Panelni ochish"), BotCommand(command="id", description="🆔 Telegram ID")],
    "admin": [BotCommand(command="start", description="Panelni ochish"), BotCommand(command="stats", description="📈 Bugungi ko'rsatkichlar"),
              BotCommand(command="id", description="Telegram ID")],
    "courier": [BotCommand(command="start", description="Panelni ochish"), BotCommand(command="active", description="📦 Aktiv buyurtmalar"),
                BotCommand(command="id", description="Telegram ID")],
}


def url(kind: str) -> str:
    return f"{C.WEBAPP_URL}{PATH[kind]}"


def open_kb(kind: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=BTN[kind], web_app=WebAppInfo(url=url(kind)))]])


def contact_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False, keyboard=[[KeyboardButton(text="📱 Raqamni tasdiqlash", request_contact=True)]])


ASK_PHONE = ("📱 Davom etish uchun telefon raqamingizni tasdiqlang.\n"
             "👇 Pastdagi <b>«Raqamni tasdiqlash»</b> tugmasini bosing. Raqam faqat buyurtmalarni yetkazish uchun ishlatiladi.")


def spawn(coro):
    t = asyncio.create_task(coro)
    TASKS.add(t)
    t.add_done_callback(TASKS.discard)


async def notify(kind: str, chat_id: int | None, text: str):
    """Bildirishnoma: xato buyurtma jarayonini buzmaydi, 4 marta qayta uriniladi."""
    bot = REG.get(kind)
    if not bot or not chat_id:
        return
    for i in range(4):
        try:
            await bot.send_message(chat_id, text, reply_markup=open_kb(kind) if C.WEBAPP_URL.startswith("https://") else None)
            return
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except TelegramForbiddenError:
            return
        except Exception:
            log.exception("notify failed")
            await asyncio.sleep(2 ** i)


def build(kind: str) -> Dispatcher:
    r, dp = Router(), Dispatcher()
    dp.include_router(r)

    @r.message(Command("id"))
    async def my_id(m: Message):
        await m.answer(f"🆔 Telegram ID: <code>{m.from_user.id}</code>")

    @r.message(CommandStart())
    async def start(m: Message):
        uid, name = m.from_user.id, html.escape(m.from_user.full_name)
        if kind == "user":
            async with Session() as s:
                cu = await s.get(Customer, uid)
                if not cu:
                    cu = Customer(tg_id=uid, name=m.from_user.full_name)
                    s.add(cu)
                    await s.commit()
            if not cu.phone_verified:  # raqam tasdiqlanmaguncha ilova tugmasi ham ko'rsatilmaydi
                return await m.answer(f"👋 Salom, <b>{name}</b>!\n\n🍽 <b>G'ijduvon Go</b> ga xush kelibsiz.\n\n{ASK_PHONE}", reply_markup=contact_kb())
            await m.answer(
                f"👋 Salom, <b>{name}</b>!\n\n🍽 <b>G'ijduvon Go</b> — buyurtma berish oson, yetkazish tez ⚡️\n\n"
                "🏪 Restoran, market va dorixonalardan\n🏠 uyingizgacha olib boramiz 🛵\n\n"
                "👇 Boshlash uchun pastdagi tugmani bosing.", reply_markup=open_kb("user"))
        elif kind == "partner":
            async with Session() as s:
                p = await s.scalar(select(Partner).where(Partner.owner_tg_id == uid))
            if p and p.is_active:
                await m.answer(f"🏪 <b>{html.escape(p.name)}</b>\n👋 Salom, {name}!\n\n🛎 Yangi buyurtmalar shu yerga xabar bo'lib keladi.\n"
                               "📊 Qabul qilish, menyu va hisobot uchun panelni oching.", reply_markup=open_kb("partner"))
            else:
                await m.answer("🔒 Siz hamkor sifatida ulanmagansiz.\nUlanish uchun administratorga Telegram ID raqamingizni yuboring:\n"
                               f"🆔 <code>{uid}</code>")
        elif kind == "courier":
            async with Session() as s:
                courier = await s.scalar(select(Courier).where(Courier.tg_id == uid))
            if courier and courier.is_active:
                await m.answer(f"🛵 <b>Kuryer: {html.escape(courier.name)}</b>\n👋 Salom, {name}!\n\n📦 Yangi buyurtmalar shu yerga keladi.\n"
                               "👇 Buyurtmalarni ko'rish uchun panelni oching.", reply_markup=open_kb("courier"))
            else:
                await m.answer("🔒 Siz kuryer sifatida ulanmagansiz.\nUlanish uchun administratorga Telegram ID raqamingizni yuboring:\n"
                               f"🆔 <code>{uid}</code>")
        else:
            if uid in C.ADMIN_IDS:
                await m.answer(f"🛠 <b>G'ijduvon Go boshqaruvi</b>\n👋 Salom, {name}!", reply_markup=open_kb("admin"))
            else:
                await m.answer(f"🔒 Bu bot faqat administratorlar uchun.\n🆔 Sizning ID: <code>{uid}</code>")

    if kind == "user":
        @r.message(F.contact)
        async def contact(m: Message):
            if m.contact.user_id != m.from_user.id:
                return await m.answer("⚠️ Iltimos, o'z raqamingizni ulashing.")
            async with Session() as s:
                cu = await s.get(Customer, m.from_user.id) or Customer(tg_id=m.from_user.id, name=m.from_user.full_name)
                cu.phone = "+" + m.contact.phone_number.lstrip("+")
                cu.phone_verified = True
                s.add(cu)
                await s.commit()
            await m.answer("✅ Raqamingiz tasdiqlandi. Rahmat! 🙌", reply_markup=ReplyKeyboardRemove())
            await m.answer("🍽 <b>G'ijduvon Go</b> — buyurtma berish oson, yetkazish tez ⚡️\n\n👇 Boshlash uchun pastdagi tugmani bosing.", reply_markup=open_kb("user"))

        @r.message()
        async def other(m: Message):  # raqam tasdiqlanmaguncha boshqa xabarlarga faqat shu eslatma
            async with Session() as s:
                cu = await s.get(Customer, m.from_user.id)
            if not cu or not cu.phone_verified:
                return await m.answer(ASK_PHONE, reply_markup=contact_kb())
            await m.answer("👇 Buyurtma berish uchun pastdagi tugmani bosing.", reply_markup=open_kb("user"))

    if kind == "admin":
        @r.message(Command("stats"))
        async def stats(m: Message):
            if m.from_user.id not in C.ADMIN_IDS:
                return
            async with Session() as s:
                sm = summarize(await period_orders(s, 1))
            await m.answer(f"📈 <b>Bugun</b>\n🧾 Buyurtmalar: {sm['orders']}\n✅ Yetkazilgan: {sm['delivered']}\n🚫 Bekor qilingan: {sm['cancelled']}\n"
                           f"💰 Aylanma: {money(sm['revenue'])}\n🚚 Yetkazish daromadi: {money(sm['delivery_income'])}\n"
                           f"🏷 Komissiya: {money(sm['commission'])}")

    if kind == "courier":
        @r.message(Command("active"))
        async def active_orders(m: Message):
            async with Session() as s:
                courier = await s.scalar(select(Courier).where(Courier.tg_id == m.from_user.id))
                if not courier or not courier.is_active:
                    return await m.answer("🔒 Siz kuryer sifatida ro'yxatdan o'tmagansiz yoki faol emassiz.")
                orders = (await s.scalars(select(Order).where(
                    Order.courier_id == courier.id,
                    Order.status.in_(["COURIER_ASSIGNED", "PICKED_UP"])
                ).order_by(Order.id.desc()))).all()

                if not orders:
                    return await m.answer("😌 Hozirda aktiv buyurtmalaringiz yo'q.", reply_markup=open_kb("courier"))

                msg = "📦 <b>Aktiv buyurtmalar:</b>\n\n"
                for o in orders:
                    msg += f"{'🛵' if o.status == 'COURIER_ASSIGNED' else '🚚'} <b>#{o.id}</b>\n📍 {html.escape(o.address_text)}\n💰 {money(o.grand_total)}\n\n"
                await m.answer(msg, reply_markup=open_kb("courier"))

    return dp


async def run_bot(kind: str, token: str):
    bot = Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    REG[kind] = bot
    try:
        await bot.set_my_commands(CMDS[kind])
        await bot.set_my_description(DESC[kind])
        if C.WEBAPP_URL.startswith("https://"):
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text=MENU[kind], web_app=WebAppInfo(url=url(kind))))
    except TelegramUnauthorizedError:
        log.error("%s bot tokeni noto'g'ri: bot ishga tushmadi", kind)
        REG.pop(kind, None)
        await bot.session.close()
        return
    except Exception:
        log.exception("bot setup failed: %s", kind)
    while True:  # tarmoq uzilishi kabi xatolarda bot jimgina to'xtab qolmasin
        try:
            await build(kind).start_polling(bot, handle_signals=False)
            return
        except asyncio.CancelledError:
            raise
        except TelegramUnauthorizedError:
            log.error("%s bot tokeni noto'g'ri: polling to'xtadi", kind)
            return
        except Exception:
            log.exception("%s bot polling yiqildi, 5 soniyadan so'ng qayta ishga tushadi", kind)
            await asyncio.sleep(5)


def start_bots():
    for kind, token in (("user", C.USER_BOT_TOKEN), ("partner", C.PARTNER_BOT_TOKEN),
                        ("admin", C.ADMIN_BOT_TOKEN), ("courier", C.COURIER_BOT_TOKEN)):
        if token:
            spawn(run_bot(kind, token))
        else:
            log.warning("%s bot token yo'q, bot ishga tushmaydi", kind)


async def stop_bots():
    for t in list(TASKS):
        t.cancel()
    for b in REG.values():
        await b.session.close()
