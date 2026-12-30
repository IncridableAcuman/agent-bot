"""Telegram Business: shaxsiy akkauntga yozganlarga bot egasi nomidan javob beradi.

Ulash: Telegram → Sozlamalar → Telegram Business → Chat-botlar → @bot_username.
"""
import logging
import time

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BusinessConnection, Message

from .. import ai
from ..common import split_text
from ..config import AI_ENABLED, BUSINESS_REPLY, OWNER_ACTIVE_MINUTES

log = logging.getLogger(__name__)
router = Router()

_owners: dict[str, int] = {}                 # business_connection_id -> akkaunt egasi ID
_owner_active: dict[tuple[str, int], float] = {}  # (connection, chat) -> egasining oxirgi xabari vaqti


async def _owner_id(bot: Bot, connection_id: str) -> int | None:
    if connection_id not in _owners:
        try:
            conn = await bot.get_business_connection(connection_id)
            _owners[connection_id] = conn.user.id
        except TelegramBadRequest as e:
            log.warning("Business ulanishini olib bo'lmadi: %s", e)
            return None
    return _owners[connection_id]


@router.business_connection()
async def on_connection(conn: BusinessConnection, bot: Bot):
    _owners[conn.id] = conn.user.id
    if conn.is_enabled:
        can_reply = conn.rights.can_reply if conn.rights else getattr(conn, "can_reply", False)
        text = "✅ Bot shaxsiy akkauntingizga ulandi. Siz band bo'lganingizda yozganlarga javob beraman."
        if not can_reply:
            text += "\n⚠️ Lekin xabarlarga javob berish huquqi berilmagan — Business sozlamalarida yoqing."
    else:
        text = "⏹ Bot shaxsiy akkauntingizdan uzildi."
    log.info("Business ulanish: %s (enabled=%s)", conn.user.id, conn.is_enabled)
    try:
        await bot.send_message(conn.user_chat_id, text)
    except TelegramBadRequest:
        pass


@router.business_message(F.text)
async def on_message(message: Message, bot: Bot):
    conn_id = message.business_connection_id
    owner = await _owner_id(bot, conn_id)
    if owner is None or not message.from_user:
        return
    key = (conn_id, message.chat.id)

    # Botning o'zi egasi nomidan yuborgan xabari — e'tibor bermaymiz
    if message.sender_business_bot:
        return
    # Akkaunt egasining o'zi yozdi — u faol, bot aralashmaydi
    if message.from_user.id == owner:
        _owner_active[key] = time.time()
        return
    if not (BUSINESS_REPLY and AI_ENABLED) or message.from_user.is_bot:
        return
    last = _owner_active.get(key)
    if last and time.time() - last < OWNER_ACTIVE_MINUTES * 60:
        return

    try:
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING, business_connection_id=conn_id)
    except TelegramBadRequest:
        pass
    answer, _ = await ai.ask(message.from_user.id, message.text, personal=True)
    if not answer:
        return  # AI xato bersa jim turamiz — egasi xabarni baribir ko'radi
    for part in split_text(answer):
        await bot.send_message(message.chat.id, part, business_connection_id=conn_id, parse_mode=None)
