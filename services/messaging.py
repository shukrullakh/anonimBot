"""Anonim yozishmalar, ruxsatlar va bot sozlamalari."""

import asyncio
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import (AppSettings, Block, Media, MediaPolicy, Message, MessageIdentity, PremiumProfile,
                             Report, User, UserPreference, utc_now)
from services.errors import BotError
from services.i18n import LANGUAGES, normalize
from services.premium import PremiumService
from services.stars import StarsService

PAGE_SIZE = 5
MAX_TEXT = 2000
RATE_LIMIT = 5
RATE_WINDOW = 60
RATE_OPTIONS = (3, 5, 10, 20)
MEDIA_KINDS = ("photo", "video", "voice", "sticker")


@dataclass(frozen=True)
class BotSettings:
    media_enabled: bool = True
    maintenance: bool = False
    rate_limit: int = RATE_LIMIT


class MessagingService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession],
                 admin_ids: frozenset[int] = frozenset(),
                 admin_username: str | None = None) -> None:
        self.sessions = sessions
        self.admin_ids = admin_ids
        self.admin_username = admin_username
        # Bitta bot jarayonida tekshirish va yozishni ketma-ket bajaradi.
        self._write_lock = asyncio.Lock()
        self.premium = PremiumService(sessions, admin_ids, self._write_lock)
        self.stars = StarsService(self.premium)

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids

    async def register(self, telegram_id: int, language_code: str | None = None) -> User:
        async with self._write_lock, self.sessions.begin() as session:
            user = await session.get(User, telegram_id)
            if user is None:
                user = User(telegram_id=telegram_id)
                session.add(user)
                await session.flush()
            if not await session.get(UserPreference, telegram_id):
                session.add(UserPreference(user_id=telegram_id,
                                           language=normalize(language_code) if language_code else "uz"))
            return user

    async def language(self, user_id: int, language_code: str | None = None) -> str:
        async with self.sessions() as session:
            pref = await session.get(UserPreference, user_id)
            return pref.language if pref else (normalize(language_code) if language_code else "uz")

    async def set_language(self, user_id: int, language: str) -> None:
        if language not in LANGUAGES:
            raise BotError("err_state")
        await self.register(user_id, language)
        async with self._write_lock, self.sessions.begin() as session:
            pref = await session.get(UserPreference, user_id)
            pref.language = language

    @staticmethod
    async def _settings(session: AsyncSession) -> BotSettings:
        row = await session.get(AppSettings, 1)
        return BotSettings(row.media_enabled, row.maintenance, row.rate_limit) if row else BotSettings()

    async def settings(self) -> BotSettings:
        async with self.sessions() as session:
            return await self._settings(session)

    async def update_setting(self, actor: int, action: str) -> BotSettings:
        if not self.is_admin(actor):
            raise BotError("err_admin")
        async with self._write_lock, self.sessions.begin() as session:
            row = await session.get(AppSettings, 1)
            if row is None:
                row = AppSettings(id=1, media_enabled=True, maintenance=False, rate_limit=RATE_LIMIT)
                session.add(row)
            if action == "media":
                row.media_enabled = not row.media_enabled
            elif action == "maintenance":
                row.maintenance = not row.maintenance
            elif action == "rate":
                row.rate_limit = RATE_OPTIONS[(RATE_OPTIONS.index(row.rate_limit) + 1) % len(RATE_OPTIONS)]
            else:
                raise BotError("err_admin")
            return BotSettings(row.media_enabled, row.maintenance, row.rate_limit)

    async def media_access(self, admin_id: int) -> dict[str, str]:
        if not self.is_admin(admin_id):
            raise BotError("err_admin")
        async with self.sessions() as session:
            rows = list(await session.scalars(select(MediaPolicy)))
            policies = {kind: "all" for kind in MEDIA_KINDS}
            policies.update({row.kind: row.access for row in rows if row.kind in MEDIA_KINDS})
            return policies

    async def toggle_media_access(self, admin_id: int, kind: str) -> dict[str, str]:
        if not self.is_admin(admin_id):
            raise BotError("err_admin")
        if kind not in MEDIA_KINDS:
            raise BotError("err_media")
        async with self._write_lock, self.sessions.begin() as session:
            row = await session.get(MediaPolicy, kind)
            if row is None:
                session.add(MediaPolicy(kind=kind, access="premium"))
            else:
                row.access = "all" if row.access == "premium" else "premium"
        return await self.media_access(admin_id)

    async def resolve_link(self, code: str) -> User | None:
        if not 1 <= len(code) <= 32:
            return None
        if code.startswith("u_") and len(code) <= 22:
            # Keep previously shared Premium links working.
            legacy_user = await self.premium.resolve_username(code[2:])
            if legacy_user:
                return legacy_user
        elif len(code) <= 20:
            named_user = await self.premium.resolve_username(code)
            if named_user:
                return named_user
        async with self.sessions() as session:
            return await session.scalar(select(User).where(User.link_code == code))

    @staticmethod
    async def _owned(session: AsyncSession, user_id: int, message_id: str) -> Message:
        message = await session.get(Message, message_id)
        if message is None or user_id not in (message.sender_id, message.recipient_id):
            raise BotError("err_message")
        return message

    async def get_message(self, user_id: int, message_id: str) -> Message:
        async with self.sessions() as session:
            return await self._owned(session, user_id, message_id)

    async def send(self, sender_id: int, recipient_id: int, body: str,
                   media_kind: str | None = None, file_id: str | None = None,
                   shared_first_name: str | None = None) -> Message:
        body = body.strip()
        if media_kind is None:
            if not body or len(body) > MAX_TEXT or file_id:
                raise BotError("err_text")
        elif (media_kind not in ("photo", "video", "voice", "sticker") or not file_id
              or len(body) > 1024 or (media_kind in ("voice", "sticker") and body)):
            raise BotError("err_caption")
        if sender_id == recipient_id:
            raise BotError("err_self")
        async with self._write_lock, self.sessions.begin() as session:
            settings = await self._settings(session)
            if settings.maintenance:
                raise BotError("err_maintenance")
            if media_kind and not settings.media_enabled:
                raise BotError("err_media")
            if media_kind:
                policy = await session.get(MediaPolicy, media_kind)
                if policy and policy.access == "premium":
                    profile = await session.get(PremiumProfile, sender_id)
                    if not profile or not profile.expires_at or profile.expires_at <= utc_now():
                        raise BotError("err_media_premium")
            if not await session.get(User, sender_id) or not await session.get(User, recipient_id):
                raise BotError("err_user")
            blocked = await session.scalar(select(Block.owner_id).where(or_(
                (Block.owner_id == recipient_id) & (Block.blocked_id == sender_id),
                (Block.owner_id == sender_id) & (Block.blocked_id == recipient_id),
            )).limit(1))
            if blocked is not None:
                raise BotError("err_blocked")
            since = utc_now() - timedelta(seconds=RATE_WINDOW)
            count = await session.scalar(select(func.count()).select_from(Message).where(
                Message.sender_id == sender_id, Message.created_at >= since
            ))
            if count >= settings.rate_limit:
                raise BotError("err_rate")
            duplicate_query = select(Message.id).where(
                Message.sender_id == sender_id, Message.recipient_id == recipient_id,
                Message.body == body, Message.created_at >= since,
            )
            if media_kind:
                duplicate_query = duplicate_query.join(Media, Media.message_id == Message.id).where(
                    Media.kind == media_kind, Media.file_id == file_id)
            else:
                duplicate_query = duplicate_query.where(~Message.media.has())
            if await session.scalar(duplicate_query.limit(1)):
                raise BotError("err_duplicate")
            message = Message(sender_id=sender_id, recipient_id=recipient_id, body=body, media=None, identity=None)
            profile = await session.get(PremiumProfile, recipient_id)
            if profile and profile.expires_at and profile.expires_at > utc_now():
                name = " ".join((shared_first_name or "").split())[:128] or None
                message.identity = MessageIdentity(first_name=name)
            if media_kind:
                message.media = Media(kind=media_kind, file_id=file_id)
            session.add(message)
            await session.flush()
            return message

    async def reveal_name(self, recipient_id: int, message_id: str) -> str:
        await self.premium.require(recipient_id)
        async with self.sessions() as session:
            message = await self._owned(session, recipient_id, message_id)
            if message.recipient_id != recipient_id or not message.identity or not message.identity.first_name:
                raise BotError("err_identity_unavailable")
            return message.identity.first_name

    async def history(self, user_id: int, page: int) -> tuple[list[Message], bool]:
        await self.premium.require(user_id)
        if not 0 <= page <= 1_000_000:
            raise BotError("err_page")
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
            raise BotError("err_page")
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
                raise BotError("err_block")
            await session.delete(block)

    async def report(self, user_id: int, message_id: str) -> None:
        async with self._write_lock, self.sessions.begin() as session:
            message = await self._owned(session, user_id, message_id)
            if message.recipient_id != user_id:
                raise BotError("err_report")
            if await session.get(Report, (message_id, user_id)):
                raise BotError("err_report_exists")
            session.add(Report(message_id=message_id, reporter_id=user_id))
