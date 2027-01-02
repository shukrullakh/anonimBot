"""Telegram buyruqlar menyusi."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand

logger = logging.getLogger(__name__)

DESCRIPTIONS = {
    "uz": ("Botni qayta ishga tushirish", "Shaxsiy havolangizni ko‘rish", "Foydalanish yo‘riqnomasi"),
    "ru": ("Перезапустить бота", "Посмотреть личную ссылку", "Инструкция по использованию"),
    "en": ("Restart the bot", "View your personal link", "How to use the bot"),
}


def bot_commands(language: str) -> list[BotCommand]:
    """Tilga mos Telegram buyruqlari ro'yxatini tuzadi."""
    return [BotCommand(command=command, description=description)
            for command, description in zip(("start", "mylink", "help"), DESCRIPTIONS[language])]


async def configure_commands(bot: Bot) -> None:
    # Uzbek is the fallback for clients without a matching language.
    """Buyruqlarni Telegram menyusiga o'rnatadi."""
    for language_code, language in (("", "uz"), ("uz", "uz"), ("ru", "ru"), ("en", "en")):
        try:
            await bot.set_my_commands(bot_commands(language), language_code=language_code)
        except TelegramAPIError as exc:
            logger.warning("Could not set commands (%s): %s", language_code or "default", type(exc).__name__)
