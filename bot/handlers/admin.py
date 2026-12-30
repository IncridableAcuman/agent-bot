"""Admin: mijozlarga javob, arizalar, statistika, ommaviy xabar, rejali postlar."""
import asyncio
import csv
import io
import re
from datetime import datetime, timedelta
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

from .. import ai, db
from ..config import ADMIN_IDS, TZ

router = Router()
router.message.filter(F.chat.type == "private", F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))

HELP = """<b>Admin buyruqlari</b>

💬 Mijozga javob: bot yuborgan xabarga <b>reply</b> qiling.

/stats — statistika
/orders — oxirgi arizalar (/orders new — faqat yangilari)
/export — barcha arizalar CSV fayl
/broadcast — barcha foydalanuvchilarga xabar
/schedule — kanal/guruhga rejali post
/posts — rejali postlar ro'yxati
/delpost ID — postni o'chirish
/reload — content/ fayllarini qayta o'qish
/cancel — joriy amalni bekor qilish"""


class Broadcast(StatesGroup):
    message = State()
    confirm = State()


class Schedule(StatesGroup):
    chat = State()
    time = State()
    message = State()


@router.message(Command("admin", "help"))
async def admin_help(message: Message):
    await message.answer(HELP)


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.")


# ---------- reply qilib mijozga javob ----------
async def _relay_target(message: Message) -> dict | bool:
    if not message.reply_to_message:
        return False
    uid = db.relay_user(message.chat.id, message.reply_to_message.message_id)
    return {"target_user": uid} if uid else False


@router.message(_relay_target)
async def reply_to_user(message: Message, bot: Bot, target_user: int):
    try:
        await bot.copy_message(target_user, message.chat.id, message.message_id)
        await message.reply("✅ Mijozga yuborildi.")
    except TelegramForbiddenError:
        db.mark_blocked(target_user)
        await message.reply("❌ Mijoz botni bloklagan.")
    except TelegramBadRequest as e:
        await message.reply(f"❌ Yuborib bo'lmadi: {escape(str(e))}")


# ---------- statistika va arizalar ----------
@router.message(Command("stats"))
async def stats(message: Message):
    s = db.stats()
    await message.answer(
        f"👥 Foydalanuvchilar: {s['users']} (faol: {s['active']})\n"
        f"📝 Arizalar: {s['orders']} (yangi: {s['new_orders']})\n"
        f"🗓 Rejali postlar: {s['posts']}"
    )


@router.message(Command("orders"))
async def orders(message: Message):
    only_new = "new" in (message.text or "")
    rows = db.recent_orders(only_new=only_new)
    if not rows:
        await message.answer("Arizalar yo'q.")
        return
    lines = [
        f"<b>№{r['id']}</b> [{r['status']}] {r['created']}\n👤 {escape(r['name'])} 📱 {escape(r['phone'])}\n📝 {escape(r['details'][:200])}"
        for r in rows
    ]
    await message.answer("\n\n".join(lines))


@router.message(Command("export"))
async def export(message: Message):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "user_id", "ism", "telefon", "tafsilot", "holat", "sana"])
    for r in db.all_orders():
        w.writerow([r["id"], r["user_id"], r["name"], r["phone"], r["details"], r["status"], r["created"]])
    data = buf.getvalue().encode("utf-8-sig")  # Excel o'zbekcha harflarni to'g'ri ochishi uchun
    await message.answer_document(BufferedInputFile(data, "arizalar.csv"))


@router.callback_query(F.data.startswith("done:"))
async def order_done(call: CallbackQuery, bot: Bot):
    oid = int(call.data.split(":")[1])
    order = db.get_order(oid)
    if not order:
        await call.answer("Ariza topilmadi")
        return
    if order["status"] != "bajarildi":
        db.set_order_status(oid, "bajarildi")
        try:
            await bot.send_message(order["user_id"], f"✅ Arizangiz №{oid} bajarildi. Rahmat!")
        except (TelegramForbiddenError, TelegramBadRequest):
            pass
    await call.message.edit_text(
        call.message.html_text + f"\n\n✅ <b>Bajarildi</b> — {escape(call.from_user.full_name)}"
    )
    await call.answer("Belgilandi")


@router.message(Command("reload"))
async def reload_content(message: Message):
    ai.load_content()
    await message.answer("✅ content/ fayllari qayta o'qildi.")


# ---------- ommaviy xabar ----------
@router.message(Command("broadcast"))
async def broadcast_start(message: Message, state: FSMContext):
    await state.set_state(Broadcast.message)
    await message.answer("Hammaga yuboriladigan xabarni yuboring (matn, rasm, video...). /cancel — bekor.")


@router.message(Broadcast.message)
async def broadcast_preview(message: Message, state: FSMContext):
    await state.update_data(msg_id=message.message_id)
    await state.set_state(Broadcast.confirm)
    n = len(db.all_user_ids())
    await message.answer(
        f"Shu xabar {n} ta foydalanuvchiga yuborilsinmi?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Ha", callback_data="bc:yes"),
            InlineKeyboardButton(text="❌ Yo'q", callback_data="bc:no"),
        ]]),
    )


@router.callback_query(Broadcast.confirm, F.data.startswith("bc:"))
async def broadcast_run(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    await call.message.edit_reply_markup()
    if call.data == "bc:no":
        await call.message.answer("Bekor qilindi.")
        return
    await call.message.answer("⏳ Yuborilmoqda...")
    ok = fail = 0
    for uid in db.all_user_ids():
        try:
            await bot.copy_message(uid, call.message.chat.id, data["msg_id"])
            ok += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                await bot.copy_message(uid, call.message.chat.id, data["msg_id"])
                ok += 1
            except Exception:
                fail += 1
        except TelegramForbiddenError:
            db.mark_blocked(uid)
            fail += 1
        except TelegramBadRequest:
            fail += 1
        await asyncio.sleep(0.05)  # Telegram limiti: ~30 xabar/soniya
    await call.message.answer(f"✅ Yuborildi: {ok}\n❌ Yetib bormadi: {fail}")


# ---------- rejali postlar ----------
def parse_time(text: str) -> tuple[datetime, str] | None:
    """'31.12.2026 09:00', '2026-12-31 09:00', 'har kuni 09:00' yoki 'bugun 18:30'."""
    t = text.strip().lower()
    m = re.fullmatch(r"(har kuni|bugun|ertaga)\s+(\d{1,2}):(\d{2})", t)
    if m:
        kind, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
        now = db.now()
        run = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if kind == "ertaga":
            run += timedelta(days=1)
        elif run <= now and kind == "har kuni":
            run += timedelta(days=1)
        return run, ("daily" if kind == "har kuni" else "none")
    for fmt in ("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(t, fmt).replace(tzinfo=TZ), "none"
        except ValueError:
            pass
    return None


@router.message(Command("schedule"))
async def schedule_start(message: Message, state: FSMContext):
    await state.set_state(Schedule.chat)
    await message.answer(
        "Qaysi kanal yoki guruhga? <code>@kanal_nomi</code> yoki <code>-100...</code> ID yozing.\n"
        "Bot u yerda admin bo'lishi kerak. /cancel — bekor."
    )


@router.message(Schedule.chat, F.text)
async def schedule_chat(message: Message, state: FSMContext, bot: Bot):
    chat_ref = message.text.strip()
    try:
        chat = await bot.get_chat(chat_ref)
    except TelegramBadRequest:
        await message.answer("Bunday chat topilmadi yoki bot u yerga qo'shilmagan. Qayta yozing:")
        return
    await state.update_data(chat_id=str(chat.id), chat_title=chat.title or chat_ref)
    await state.set_state(Schedule.time)
    await message.answer(
        f"✅ {escape(chat.title or chat_ref)}\n\nQachon yuborilsin? Misollar:\n"
        "<code>31.12.2026 09:00</code>\n<code>bugun 18:30</code>\n<code>ertaga 10:00</code>\n"
        "<code>har kuni 09:00</code> (har kuni takrorlanadi)"
    )


@router.message(Schedule.time, F.text)
async def schedule_time(message: Message, state: FSMContext):
    parsed = parse_time(message.text)
    if not parsed:
        await message.answer("Vaqt formatini tushunmadim. Masalan: <code>31.12.2026 09:00</code>")
        return
    run_at, repeat = parsed
    if run_at <= db.now():
        await message.answer("Bu vaqt o'tib ketgan. Kelajakdagi vaqtni yozing:")
        return
    await state.update_data(run_at=run_at.isoformat(), repeat=repeat)
    await state.set_state(Schedule.message)
    await message.answer("Endi postni yuboring (matn, rasm, video — xuddi kanalda chiqadigandek).\n"
                         "⚠️ Bu xabarni chatdan o'chirmang, bot uni nusxalab yuboradi.")


@router.message(Schedule.message)
async def schedule_message(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    run_at = datetime.fromisoformat(data["run_at"])
    pid = db.add_post(data["chat_id"], message.chat.id, message.message_id, run_at, data["repeat"])
    rep = " (har kuni)" if data["repeat"] == "daily" else ""
    await message.answer(
        f"✅ Post #{pid} rejalashtirildi: {escape(data['chat_title'])} — {run_at:%d.%m.%Y %H:%M}{rep}"
    )


@router.message(Command("posts"))
async def posts(message: Message):
    rows = db.active_posts()
    if not rows:
        await message.answer("Rejali postlar yo'q.")
        return
    lines = []
    for p in rows:
        t = datetime.fromisoformat(p["run_at"])
        rep = " 🔁 har kuni" if p["repeat"] == "daily" else ""
        lines.append(f"#{p['id']} → <code>{p['chat_id']}</code> — {t:%d.%m.%Y %H:%M}{rep}")
    await message.answer("\n".join(lines) + "\n\nO'chirish: /delpost ID")


@router.message(Command("delpost"))
async def delpost(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].lstrip("#").isdigit():
        await message.answer("Masalan: /delpost 3")
        return
    ok = db.deactivate_post(int(parts[1].lstrip("#")))
    await message.answer("✅ O'chirildi." if ok else "Bunday faol post yo'q.")
