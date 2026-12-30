"""AnonimBot ishga tushirish nuqtasi."""

import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.types import ErrorEvent

from config import load_settings
from database.engine import Database
from handlers.main import router
from services.errors import BotError
from services.messaging import MessagingService

logger = logging.getLogger(__name__)


async def handle_error(event: ErrorEvent, bot: Bot) -> bool:
    error = event.exception
    if isinstance(error, BotError):
        text = str(error)
    else:
        # Xabar matni, token va ichki ID larni logga yozmaymiz.
        logger.error("Update xatosi: %s", type(error).__name__)
        text = "Xatolik yuz berdi. Keyinroq qayta urinib ko‘ring."
    try:
        if event.update.callback_query:
            await event.update.callback_query.answer(text, show_alert=True)
        elif event.update.message:
            await event.update.message.answer(text)
    except Exception as exc:
        logger.warning("Xato xabari yetkazilmadi: %s", type(exc).__name__)
    return True


async def main() -> None:
    os.umask(0o077)
    settings = load_settings()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    database = Database(settings.database_url)
    try:
        await database.initialize()
        bot = Bot(token=settings.bot_token, default=DefaultBotProperties(link_preview_is_disabled=True))
        dispatcher = Dispatcher()
        dispatcher.include_router(router)
        dispatcher.errors.register(handle_error)
        await dispatcher.start_polling(bot, messaging=MessagingService(database.sessions))
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
