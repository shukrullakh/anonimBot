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
from services.commands import configure_commands
from services.errors import BotError
from services.i18n import normalize, tr
from services.messaging import MessagingService

logger = logging.getLogger(__name__)


async def handle_error(event: ErrorEvent, messaging: MessagingService) -> bool:
    """Bot xatolarini foydalanuvchiga xavfsiz matn bilan bildiradi."""
    error = event.exception
    update = event.update
    user = update.callback_query.from_user if update.callback_query else (
        update.message.from_user if update.message else None)
    lang = normalize(user.language_code) if user else "uz"
    if user:
        try:
            lang = await messaging.language(user.id, user.language_code)
        except Exception:
            pass
    if isinstance(error, BotError):
        try:
            text = tr(str(error), lang)
        except KeyError:
            text = tr("err_generic", lang)
    else:
        # Never log message contents, tokens, or internal IDs.
        logger.error("Update error: %s", type(error).__name__)
        text = tr("err_generic", lang)
    try:
        if update.callback_query:
            await update.callback_query.answer(text, show_alert=True)
        elif update.message:
            await update.message.answer(text)
    except Exception as exc:
        logger.warning("Could not deliver error message: %s", type(exc).__name__)
    return True


async def main() -> None:
    """Bazani tayyorlaydi va botni polling rejimida ishga tushiradi."""
    os.umask(0o077)
    settings = load_settings()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    database = Database(settings.database_url)
    try:
        await database.initialize()
        bot = Bot(token=settings.bot_token, default=DefaultBotProperties(link_preview_is_disabled=True))
        await configure_commands(bot)
        messaging = MessagingService(database.sessions, settings.admin_ids, settings.admin_username)
        await messaging.initialize_credits()
        dispatcher = Dispatcher()
        dispatcher.include_router(router)
        dispatcher.errors.register(handle_error)
        await dispatcher.start_polling(bot, messaging=messaging)
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
