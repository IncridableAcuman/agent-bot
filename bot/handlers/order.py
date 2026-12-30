"""Ariza/buyurtma qabul qilish: ism -> telefon -> tafsilot -> tasdiqlash."""
import re
from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           KeyboardButton, Message, ReplyKeyboardMarkup)

from .. import db
from ..common import BTN_CANCEL, BTN_ORDER, CANCEL_KB, MAIN_KB, notify_admins, user_label

router = Router()


class Order(StatesGroup):
    name = State()
    phone = State()
    details = State()
    confirm = State()


PHONE_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="📱 Raqamni yuborish", request_contact=True)],
              [KeyboardButton(text=BTN_CANCEL)]],
    resize_keyboard=True,
)
CONFIRM_KB = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="✅ Yuborish", callback_data="order:send"),
    InlineKeyboardButton(text="❌ Bekor", callback_data="order:cancel"),
]])


@router.message(F.chat.type == "private", F.text == BTN_ORDER)
async def order_start(message: Message, state: FSMContext):
    await state.set_state(Order.name)
    await message.answer("Ismingizni kiriting:", reply_markup=CANCEL_KB)


@router.message(F.text == BTN_CANCEL)
async def order_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.", reply_markup=MAIN_KB)


@router.message(Order.name, F.text)
async def order_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip()[:100])
    await state.set_state(Order.phone)
    await message.answer("Telefon raqamingizni yuboring (tugmani bosing yoki yozing):", reply_markup=PHONE_KB)


@router.message(Order.phone, F.contact | F.text)
async def order_phone(message: Message, state: FSMContext):
    phone = message.contact.phone_number if message.contact else message.text.strip()
    if len(re.sub(r"\D", "", phone)) < 9:
        await message.answer("Raqam noto'g'ri ko'rinadi. Masalan: +998901234567")
        return
    await state.update_data(phone=phone)
    await state.set_state(Order.details)
    await message.answer("Nima kerakligini qisqacha yozing (xizmat, miqdor, manzil...):", reply_markup=CANCEL_KB)


@router.message(Order.details, F.text)
async def order_details(message: Message, state: FSMContext):
    await state.update_data(details=message.text.strip()[:2000])
    data = await state.get_data()
    await state.set_state(Order.confirm)
    await message.answer(
        "Arizangizni tekshiring:\n\n"
        f"👤 {escape(data['name'])}\n📱 {escape(data['phone'])}\n📝 {escape(data['details'])}",
        reply_markup=CONFIRM_KB,
    )


@router.callback_query(Order.confirm, F.data == "order:send")
async def order_send(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    oid = db.add_order(call.from_user.id, data["name"], data["phone"], data["details"])
    await call.message.edit_reply_markup()
    await call.message.answer(f"✅ Arizangiz qabul qilindi (№{oid}). Tez orada bog'lanamiz!", reply_markup=MAIN_KB)
    await notify_admins(
        bot,
        f"🆕 <b>Yangi ariza №{oid}</b>\n\n"
        f"👤 {escape(data['name'])}\n📱 {escape(data['phone'])}\n📝 {escape(data['details'])}\n\n"
        f"Telegram: {user_label(call.from_user)}\n<i>Reply qilsangiz javob mijozga boradi.</i>",
        user_id=call.from_user.id,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Bajarildi", callback_data=f"done:{oid}")
        ]]),
    )
    await call.answer()


@router.callback_query(F.data == "order:cancel")
async def order_cancel_cb(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_reply_markup()
    await call.message.answer("Bekor qilindi.", reply_markup=MAIN_KB)
    await call.answer()


@router.message(Order.name)
@router.message(Order.details)
async def need_text(message: Message):
    await message.answer("Iltimos, matn ko'rinishida yozing.")
