"""AnonimBot kirish nuqtasi. Handlerlar keyingi bosqichda ulanadi."""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from config import load_settings


async def main() -> None:
    settings = load_settings()
    logging.basicConfig(level=logging.INFO)
    bot = Bot(token=settings.bot_token)
    dispatcher = Dispatcher()
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
