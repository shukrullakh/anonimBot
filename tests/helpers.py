"""Sinovlar uchun xabar va ism tekshiruvi yordamchilari."""

from sqlalchemy import select
from database.models import Message


async def stored_messages(service, user_id):
    """Testlar uchun saqlangan yozuvlarni tekshirish."""
    async with service.sessions() as session:
        return list(await session.scalars(select(Message).where(
            (Message.sender_id == user_id) | (Message.recipient_id == user_id)
        ).order_by(Message.created_at.desc(), Message.id.desc())))


async def open_identity(service, recipient_id, message_id, source="new", name="Ali"):
    """Telegramning joriy ismini sinov qiymati bilan almashtiradi."""
    async def resolve_name(sender_id):
        """Sinov uchun joriy Telegram ismini qaytaradi."""
        return name

    return await service.open_identity(recipient_id, message_id, source, resolve_name=resolve_name)
