"""Umumiy yordamchilar: klaviaturalar, admin'ga yo'naltirish."""
import asyncio
import logging
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, User

from . import db
from .config import ADMIN_IDS

log = logging.getLogger(__name__)

BTN_ORDER = "📝 Ariza qoldirish"
BTN_SERVICES = "ℹ️ Xizmatlar va narxlar"
BTN_CONTACTS = "📞 Aloqa"
BTN_SUPPORT = "💬 Admin bilan bog'lanish"
BTN_BACK = "⬅️ Menyu"
BTN_CANCEL = "❌ Bekor qilish"

MAIN_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=BTN_ORDER)],
        [KeyboardButton(text=BTN_SERVICES), KeyboardButton(text=BTN_CONTACTS)],
        [KeyboardButton(text=BTN_SUPPORT)],
    ],
    resize_keyboard=True,
    input_field_placeholder="Savolingizni yozing...",
)
BACK_KB = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=BTN_BACK)]], resize_keyboard=True)
CANCEL_KB = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=BTN_CANCEL)]], resize_keyboard=True)


def user_label(u: User) -> str:
    name = escape(u.full_name)
    uname = f" @{u.username}" if u.username else ""
    return f'<a href="tg://user?id={u.id}">{name}</a>{uname} (<code>{u.id}</code>)'


async def relay_to_admins(bot: Bot, message: Message, note: str = "") -> bool:
    """Mijoz xabarini adminlarga yuboradi. Admin reply qilsa — javob mijozga boradi."""
    header = (
        f"📩 {user_label(message.from_user)}{note}\n"
        "<i>Javob berish uchun shu xabarga (yoki pastdagisiga) reply qiling.</i>"
    )
    sent = False
    for admin in ADMIN_IDS:
        try:
            h = await bot.send_message(admin, header)
            c = await bot.copy_message(admin, message.chat.id, message.message_id)
            db.add_relay(admin, h.message_id, message.from_user.id)
            db.add_relay(admin, c.message_id, message.from_user.id)
            sent = True
        except (TelegramForbiddenError, TelegramBadRequest) as e:
            log.warning("Admin %s ga yuborib bo'lmadi (botni /start qilganmi?): %s", admin, e)
    return sent


async def notify_admins(bot: Bot, text: str, user_id: int | None = None, **kwargs) -> None:
    for admin in ADMIN_IDS:
        try:
            m = await bot.send_message(admin, text, **kwargs)
            if user_id:
                db.add_relay(admin, m.message_id, user_id)
        except (TelegramForbiddenError, TelegramBadRequest) as e:
            log.warning("Admin %s ga yuborib bo'lmadi: %s", admin, e)


def split_text(text: str, limit: int = 4000) -> list[str]:
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        cut = cut if cut > 0 else limit
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    return parts + [text] if text else parts


async def delete_later(message: Message, seconds: int) -> None:
    async def _job():
        await asyncio.sleep(seconds)
        try:
            await message.delete()
        except TelegramBadRequest:
            pass

    asyncio.create_task(_job())
