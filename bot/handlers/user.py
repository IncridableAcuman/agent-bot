"""Shaxsiy chatdagi mijozlar: menyu, FAQ, AI javoblar, admin bilan yozishma."""
from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from .. import ai, db
from ..common import (BACK_KB, BTN_BACK, BTN_CONTACTS, BTN_SERVICES, BTN_SUPPORT, MAIN_KB,
                      relay_to_admins, split_text)
from ..config import AI_ENABLED, read_content

router = Router()
router.message.filter(F.chat.type == "private")


class Support(StatesGroup):
    chatting = State()


@router.message(CommandStart())
@router.message(F.text == BTN_BACK)
async def start(message: Message, state: FSMContext):
    await state.clear()
    u = message.from_user
    db.upsert_user(u.id, u.full_name, u.username)
    text = read_content("welcome.txt") or "Assalomu alaykum! Savolingizni yozing."
    await message.answer(text.replace("{name}", u.first_name or ""), reply_markup=MAIN_KB)


@router.message(F.text == BTN_SERVICES)
async def services(message: Message):
    await message.answer(read_content("services.txt") or "Ma'lumot tez orada qo'shiladi.")


@router.message(F.text == BTN_CONTACTS)
async def contacts(message: Message):
    await message.answer(read_content("contacts.txt") or "Ma'lumot tez orada qo'shiladi.")


@router.message(F.text == BTN_SUPPORT)
async def support_start(message: Message, state: FSMContext):
    await state.set_state(Support.chatting)
    await message.answer(
        "Xabaringizni yozing — admin imkon qadar tez javob beradi.\n"
        "Matn, rasm, ovozli xabar yuborishingiz mumkin.",
        reply_markup=BACK_KB,
    )


@router.message(Support.chatting)
async def support_message(message: Message, bot: Bot):
    if await relay_to_admins(bot, message):
        await message.reply("✅ Adminga yuborildi.")
    else:
        await message.reply("Hozircha admin bilan bog'lanib bo'lmadi, keyinroq urinib ko'ring.")


@router.message(F.text)
async def any_text(message: Message, bot: Bot):
    u = message.from_user
    db.upsert_user(u.id, u.full_name, u.username)

    # 1) Tayyor javob (kalit so'z bo'yicha)
    if answer := ai.faq_answer(message.text):
        await message.answer(answer)
        return

    # 2) AI javobi
    if AI_ENABLED:
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        answer, handoff = await ai.ask(u.id, message.text)
        if answer:
            for part in split_text(answer):
                await message.answer(part, parse_mode=None)
        if not handoff:
            return
        await relay_to_admins(bot, message, note="\n🤖 AI javob bera olmadi")
        if not answer:
            await message.answer("Savolingiz adminga yuborildi, tez orada javob beramiz.")
        return

    # 3) AI o'chiq — adminga
    await relay_to_admins(bot, message)
    await message.answer("Savolingiz adminga yuborildi, tez orada javob beramiz.")


@router.message()
async def any_other(message: Message, bot: Bot):
    """Rasm, ovoz, fayl va h.k. — adminga yuboriladi."""
    await relay_to_admins(bot, message)
    await message.answer("✅ Xabaringiz adminga yuborildi.")
