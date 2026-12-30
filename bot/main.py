import asyncio
import logging
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat

from . import ai, db
from .common import notify_admins
from .config import ADMIN_IDS, BOT_TOKEN
from .handlers import admin, business, moderation, order, user

log = logging.getLogger("bot")


async def scheduler_loop(bot: Bot) -> None:
    """Har 20 soniyada vaqti kelgan rejali postlarni yuboradi."""
    while True:
        for p in db.due_posts():
            try:
                await bot.copy_message(p["chat_id"], p["from_chat"], p["message_id"])
                log.info("Post #%s yuborildi", p["id"])
            except (TelegramBadRequest, TelegramForbiddenError) as e:
                log.error("Post #%s yuborilmadi: %s", p["id"], e)
                await notify_admins(bot, f"❌ Rejali post #{p['id']} yuborilmadi: {e}")
            if p["repeat"] == "daily":
                nxt = datetime.fromisoformat(p["run_at"])
                while nxt <= db.now():
                    nxt += timedelta(days=1)
                db.update_post_time(p["id"], nxt)
            else:
                db.deactivate_post(p["id"])
        await asyncio.sleep(20)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not BOT_TOKEN or BOT_TOKEN.startswith("123456"):
        raise SystemExit("BOT_TOKEN .env faylida ko'rsatilmagan")
    if not ADMIN_IDS:
        log.warning("ADMIN_IDS bo'sh — arizalar va savollar hech kimga bormaydi")

    db.init()
    ai.load_content()

    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    # Tartib muhim: guruh moderatsiyasi -> admin -> ariza -> mijoz (umumiy javoblar oxirida)
    dp.include_routers(business.router, moderation.router, admin.router, order.router, user.router)

    await bot.set_my_commands([BotCommand(command="start", description="Bosh menyu")])
    for admin_id in ADMIN_IDS:
        try:
            await bot.set_my_commands(
                [BotCommand(command=c, description=d) for c, d in [
                    ("start", "Bosh menyu"), ("admin", "Admin buyruqlari"), ("stats", "Statistika"),
                    ("orders", "Arizalar"), ("export", "Arizalar CSV"), ("broadcast", "Ommaviy xabar"),
                    ("schedule", "Rejali post"), ("posts", "Rejali postlar"), ("reload", "Kontentni yangilash"),
                ]],
                scope=BotCommandScopeChat(chat_id=admin_id),
            )
        except TelegramBadRequest:
            log.warning("Admin %s hali botni /start qilmagan", admin_id)

    asyncio.create_task(scheduler_loop(bot))
    me = await bot.get_me()
    log.info("Bot ishga tushdi: @%s", me.username)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
