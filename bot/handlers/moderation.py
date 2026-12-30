"""Guruh moderatsiyasi: kutib olish, reklama/havola/so'kinishlarni o'chirish, ogohlantirish va mute."""
import logging
import re
import time
from datetime import timedelta
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import ChatPermissions, Message

from .. import db
from ..common import delete_later
from ..config import (ADMIN_IDS, MOD_DELETE_FORWARDS, MOD_DELETE_LINKS, MOD_DELETE_SERVICE_MSGS,
                      MUTE_MINUTES, WARN_LIMIT, WELCOME_TEXT, read_content)

log = logging.getLogger(__name__)
router = Router()
router.message.filter(F.chat.type.in_({"group", "supergroup"}))

LINK_RE = re.compile(r"(https?://|www\.|t\.me/|telegram\.me/|\b[\w-]+\.(com|ru|uz|org|net|me)\b)", re.I)
_admin_cache: dict[tuple[int, int], tuple[bool, float]] = {}


def banned_words() -> list[str]:
    return [w.strip().lower() for w in read_content("banned_words.txt").splitlines() if w.strip() and not w.startswith("#")]


async def is_admin(bot: Bot, message: Message) -> bool:
    if message.sender_chat and message.sender_chat.id == message.chat.id:
        return True  # anonim admin
    if message.from_user.id in ADMIN_IDS or message.from_user.id == 777000:  # 777000 = bog'langan kanal
        return True
    key = (message.chat.id, message.from_user.id)
    cached = _admin_cache.get(key)
    if cached and time.time() - cached[1] < 300:
        return cached[0]
    try:
        member = await bot.get_chat_member(message.chat.id, message.from_user.id)
        result = member.status in ("administrator", "creator")
    except TelegramBadRequest:
        result = False
    _admin_cache[key] = (result, time.time())
    return result


@router.message(F.new_chat_members)
async def welcome(message: Message):
    if MOD_DELETE_SERVICE_MSGS:
        try:
            await message.delete()
        except TelegramBadRequest:
            pass
    for user in message.new_chat_members:
        if user.is_bot:
            continue
        m = await message.answer(WELCOME_TEXT.replace("{name}", escape(user.first_name or "")))
        await delete_later(m, 120)


@router.message(F.left_chat_member)
async def left(message: Message):
    if MOD_DELETE_SERVICE_MSGS:
        try:
            await message.delete()
        except TelegramBadRequest:
            pass


def violation(message: Message) -> str | None:
    text = message.text or message.caption or ""
    entities = (message.entities or []) + (message.caption_entities or [])

    if MOD_DELETE_FORWARDS and message.forward_origin:
        return "boshqa joydan forward qilingan xabar"
    if MOD_DELETE_LINKS:
        if any(e.type in ("url", "text_link") for e in entities) or LINK_RE.search(text):
            return "havola/reklama"
    low = text.lower()
    if any(re.search(rf"\b{re.escape(w)}\b", low) for w in banned_words()):
        return "taqiqlangan so'z"
    return None


@router.message()
async def moderate(message: Message, bot: Bot):
    if not message.from_user or await is_admin(bot, message):
        return
    reason = violation(message)
    if not reason:
        return
    try:
        await message.delete()
    except TelegramBadRequest:
        log.warning("Xabarni o'chirib bo'lmadi — bot guruhda admin emas (%s)", message.chat.id)
        return

    user = message.from_user
    count = db.add_warn(message.chat.id, user.id)
    name = escape(user.first_name or "Foydalanuvchi")
    if count >= WARN_LIMIT:
        db.reset_warns(message.chat.id, user.id)
        try:
            await bot.restrict_chat_member(
                message.chat.id, user.id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=timedelta(minutes=MUTE_MINUTES),
            )
            text = f"🔇 {name} {MUTE_MINUTES // 60} soatga yozishdan cheklandi ({reason})."
        except TelegramBadRequest:
            text = f"⚠️ {name}, ogohlantirishlar limiti tugadi ({reason})."
    else:
        text = f"⚠️ {name}, {reason} mumkin emas. Ogohlantirish {count}/{WARN_LIMIT}."
    m = await message.answer(text)
    await delete_later(m, 30)
