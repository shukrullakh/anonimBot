"""Har bir yangilanish uchun saqlangan tilni tanlaydi."""

from aiogram import BaseMiddleware

from services.messaging import MessagingService


class LocalizationMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = event.from_user
        messaging: MessagingService = data["messaging"]
        data["lang"] = await messaging.language(user.id, user.language_code) if user else "uz"
        return await handler(event, data)
