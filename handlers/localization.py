"""Har bir yangilanish uchun saqlangan tilni tanlaydi."""

from aiogram import BaseMiddleware
from sqlalchemy.exc import SQLAlchemyError

from services.messaging import MessagingService


class LocalizationMiddleware(BaseMiddleware):
    """Har bir yangilanish uchun foydalanuvchi tilini tanlaydi."""
    async def __call__(self, handler, event, data):
        """Yangilanishga tilni biriktirib keyingi handlerni chaqiradi."""
        user = event.from_user
        messaging: MessagingService = data["messaging"]
        if user:
            try:
                await messaging.admin.touch(user.id)
            except SQLAlchemyError:
                pass  # Statistikadagi xato bot ishini to‘xtatmasin.
        data["lang"] = await messaging.language(user.id, user.language_code) if user else "uz"
        return await handler(event, data)
