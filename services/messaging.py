"""Anonim yozishmalar uchun ruxsat, saqlash va spam nazorati."""

import asyncio
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import Block, Message, Report, User, utc_now
from services.errors import BotError

PAGE_SIZE = 5
MAX_TEXT = 2000
RATE_LIMIT = 5
RATE_WINDOW = 60


class MessagingService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.sessions = sessions
        # Bitta bot jarayonida tekshirish va yozishni ketma-ket bajaradi.
        self._write_lock = asyncio.Lock()

    async def register(self, telegram_id: int) -> User:
        async with self._write_lock, self.sessions.begin() as session:
            user = await session.get(User, telegram_id)
            if user is None:
                user = User(telegram_id=telegram_id)
                session.add(user)
                await session.flush()
            return user

    async def resolve_link(self, code: str) -> User | None:
        if not 1 <= len(code) <= 32:
            return None
        async with self.sessions() as session:
            return await session.scalar(select(User).where(User.link_code == code))

    @staticmethod
    async def _owned(session: AsyncSession, user_id: int, message_id: str) -> Message:
        message = await session.get(Message, message_id)
        if message is None or user_id not in (message.sender_id, message.recipient_id):
            raise BotError("Xabar topilmadi.")
        return message

    async def get_message(self, user_id: int, message_id: str) -> Message:
        async with self.sessions() as session:
            return await self._owned(session, user_id, message_id)

    async def send(self, sender_id: int, recipient_id: int, body: str) -> Message:
        body = body.strip()
        if not body or len(body) > MAX_TEXT:
            raise BotError(f"Matn 1–{MAX_TEXT} belgidan iborat bo‘lsin.")
        if sender_id == recipient_id:
            raise BotError("O‘zingizga xabar yubora olmaysiz.")
        async with self._write_lock, self.sessions.begin() as session:
            if not await session.get(User, sender_id) or not await session.get(User, recipient_id):
                raise BotError("Foydalanuvchi topilmadi. /start ni bosing.")
            blocked = await session.scalar(select(Block.owner_id).where(or_(
                (Block.owner_id == recipient_id) & (Block.blocked_id == sender_id),
                (Block.owner_id == sender_id) & (Block.blocked_id == recipient_id),
            )).limit(1))
            if blocked is not None:
                raise BotError("Bu foydalanuvchiga xabar yuborib bo‘lmaydi.")
            since = utc_now() - timedelta(seconds=RATE_WINDOW)
            count = await session.scalar(select(func.count()).select_from(Message).where(
                Message.sender_id == sender_id, Message.created_at >= since
            ))
            if count >= RATE_LIMIT:
                raise BotError("Juda tez yuboryapsiz. Bir daqiqadan keyin urinib ko‘ring.")
            duplicate = await session.scalar(select(Message.id).where(
                Message.sender_id == sender_id, Message.recipient_id == recipient_id,
                Message.body == body, Message.created_at >= since,
            ).limit(1))
            if duplicate:
                raise BotError("Bu xabar yaqinda yuborilgan.")
            message = Message(sender_id=sender_id, recipient_id=recipient_id, body=body)
            session.add(message)
            await session.flush()
            return message

    async def history(self, user_id: int, page: int) -> tuple[list[Message], bool]:
        if not 0 <= page <= 1_000_000:
            raise BotError("Sahifa topilmadi.")
        async with self.sessions() as session:
            rows = list(await session.scalars(select(Message).where(or_(
                Message.sender_id == user_id, Message.recipient_id == user_id
            )).order_by(Message.created_at.desc(), Message.id.desc())
                .offset(page * PAGE_SIZE).limit(PAGE_SIZE + 1)))
            return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE

    async def block(self, user_id: int, message_id: str) -> None:
        async with self._write_lock, self.sessions.begin() as session:
            message = await self._owned(session, user_id, message_id)
            other = message.recipient_id if message.sender_id == user_id else message.sender_id
            if not await session.get(Block, (user_id, other)):
                session.add(Block(owner_id=user_id, blocked_id=other))

    async def blocks(self, user_id: int, page: int) -> tuple[list[Block], bool]:
        if not 0 <= page <= 1_000_000:
            raise BotError("Sahifa topilmadi.")
        async with self.sessions() as session:
            rows = list(await session.scalars(select(Block).where(Block.owner_id == user_id)
                .order_by(Block.created_at.desc(), Block.id.desc())
                .offset(page * PAGE_SIZE).limit(PAGE_SIZE + 1)))
            return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE

    async def unblock(self, user_id: int, block_id: str) -> None:
        async with self._write_lock, self.sessions.begin() as session:
            block = await session.scalar(select(Block).where(
                Block.owner_id == user_id, Block.id == block_id
            ))
            if block is None:
                raise BotError("Blok topilmadi.")
            await session.delete(block)

    async def report(self, user_id: int, message_id: str) -> None:
        async with self._write_lock, self.sessions.begin() as session:
            message = await self._owned(session, user_id, message_id)
            if message.recipient_id != user_id:
                raise BotError("Faqat kelgan xabarni shikoyat qilish mumkin.")
            if await session.get(Report, (message_id, user_id)):
                raise BotError("Bu xabar bo‘yicha shikoyat allaqachon saqlangan.")
            session.add(Report(message_id=message_id, reporter_id=user_id))
