"""Anonim yozishmalar, ruxsatlar va bot sozlamalari."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import (
    AppSettings, Block, BlockEvidence, DeliveredMessage, IdentityView,
    IdentityVisibility, Media, MediaPolicy, Message, NameFeatureEpoch,
    PremiumProfile, Report, User, UserPreference, utc_now,
)
from services.admin import AdminService
from services.credits import credit_status, daily_limit, set_limit, settle
from services.errors import BotError
from services.i18n import LANGUAGES
from services.moderation import ModerationService
from services.premium import PremiumService
from services.stars import StarsService

PAGE_SIZE = 5
MAX_TEXT = 2000
RATE_LIMIT = 5
RATE_WINDOW = 60
RATE_OPTIONS = (3, 5, 10, 20)
MEDIA_KINDS = ("photo", "video", "voice", "sticker", "gif", "audio")
MEDIA_FEATURES = {kind: kind for kind in MEDIA_KINDS} | {"audiodoc": "audio", "gifdoc": "gif"}
FEATURES = ("text", *MEDIA_KINDS, "reply", "block", "rank", "name_new", "name_old")
FEATURE_MODES = ("off", "all", "premium")


@dataclass(frozen=True)
class BotSettings:
    """Botning umumiy sozlamalarini ifodalaydi."""
    media_enabled: bool = True
    maintenance: bool = False
    rate_limit: int = RATE_LIMIT


@dataclass(frozen=True)
class IdentityResult:
    """Ism ko'rish amalining holati va natijasini saqlaydi."""
    status: str
    name: str | None = None
    sender_id: int | None = None


class MessagingService:
    """Xabarlar, ruxsatlar va foydalanuvchi sozlamalarini boshqaradi."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession],
                 admin_ids: frozenset[int] = frozenset(),
                 admin_username: str | None = None) -> None:
        """Obyekt uchun zarur bog'lanish va sozlamalarni tayyorlaydi."""
        self.sessions = sessions
        self.admin_ids = admin_ids
        self.admin_username = admin_username
        # Bitta bot jarayonida tekshirish va yozishni ketma-ket bajaradi.
        self._write_lock = asyncio.Lock()
        self.premium = PremiumService(sessions, admin_ids, self._write_lock)
        self.stars = StarsService(self.premium)
        self.admin = AdminService(self)
        self.moderation = ModerationService(self)

    def is_admin(self, user_id: int) -> bool:
        """Telegram ID adminlar ro'yxatida borligini tekshiradi."""
        return user_id in self.admin_ids

    async def register(self, telegram_id: int, language_code: str | None = None) -> User:
        """Foydalanuvchi va standart sozlamalarini bazaga yozadi."""
        async with self._write_lock, self.sessions.begin() as session:
            user = await session.get(User, telegram_id)
            if user is None:
                user = User(telegram_id=telegram_id)
                session.add(user)
                await session.flush()
            if not await session.get(UserPreference, telegram_id):
                session.add(UserPreference(user_id=telegram_id, language="uz"))
            if not await session.get(IdentityVisibility, telegram_id):
                session.add(IdentityVisibility(user_id=telegram_id, share_name=True))
            return user

    async def language(self, user_id: int, language_code: str | None = None) -> str:
        """Saqlangan tilni yoki standart o'zbek tilini qaytaradi."""
        async with self.sessions() as session:
            pref = await session.get(UserPreference, user_id)
            return pref.language if pref else "uz"

    async def set_language(self, user_id: int, language: str) -> None:
        """Foydalanuvchi tilini saqlaydi."""
        if language not in LANGUAGES:
            raise BotError("err_state")
        await self.register(user_id, language)
        async with self._write_lock, self.sessions.begin() as session:
            pref = await session.get(UserPreference, user_id)
            if pref is None:
                session.add(UserPreference(user_id=user_id, language=language))
            else:
                pref.language = language

    @staticmethod
    async def _settings(session: AsyncSession) -> BotSettings:
        """Bazadan umumiy bot sozlamalarini o'qiydi."""
        row = await session.get(AppSettings, 1)
        return BotSettings(row.media_enabled, row.maintenance, row.rate_limit) if row else BotSettings()

    async def settings(self) -> BotSettings:
        """Umumiy bot sozlamalarini qaytaradi."""
        async with self.sessions() as session:
            return await self._settings(session)

    async def update_setting(self, actor: int, action: str) -> BotSettings:
        """Admin ruxsati bilan umumiy sozlamani o'zgartiradi."""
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

    @staticmethod
    async def _feature_mode(session: AsyncSession, kind: str) -> str:
        """Funksiya uchun saqlangan ruxsat rejimini o'qiydi."""
        if kind not in FEATURES:
            raise BotError("err_feature")
        row = await session.get(MediaPolicy, kind)
        if row:
            return row.access
        if kind == "block":
            return "premium"
        if kind in ("name_new", "name_old"):
            legacy = await session.get(MediaPolicy, "name")
            return legacy.access if legacy else "premium"
        return "all"

    async def feature_modes(self, admin_id: int) -> dict[str, str]:
        """Barcha funksiyalarning ruxsat rejimlarini qaytaradi."""
        self.admin.check(admin_id)
        async with self.sessions() as session:
            return {kind: await self._feature_mode(session, kind) for kind in FEATURES}

    async def set_feature(self, admin_id: int, kind: str, mode: str) -> None:
        """Admin tanlagan funksiya rejimini saqlaydi."""
        self.admin.check(admin_id)
        if kind not in FEATURES or mode not in FEATURE_MODES or (kind in ("name_new", "name_old", "block") and mode == "all"):
            raise BotError("err_feature")
        async with self._write_lock, self.sessions.begin() as session:
            row = await session.get(MediaPolicy, kind)
            if row:
                row.access = mode
            else:
                session.add(MediaPolicy(kind=kind, access=mode))

    async def _require_feature(self, session: AsyncSession, user_id: int, kind: str) -> str:
        """Funksiya rejimi va zarur Premium huquqini tekshiradi."""
        mode = await self._feature_mode(session, kind)
        if mode == "off":
            raise BotError("err_feature_off")
        if mode == "premium":
            profile = await session.get(PremiumProfile, user_id)
            if not profile or not profile.expires_at or profile.expires_at <= utc_now():
                raise BotError("err_media_premium" if kind in MEDIA_KINDS else "err_premium")
        return mode

    async def require_feature(self, user_id: int, kind: str) -> str:
        """Funksiyadan foydalanish ruxsatini tekshiradi."""
        async with self.sessions() as session:
            return await self._require_feature(session, user_id, kind)

    async def media_access(self, admin_id: int) -> dict[str, str]:
        """Media turlari uchun yuborish ruxsatlarini qaytaradi."""
        if not self.is_admin(admin_id):
            raise BotError("err_admin")
        async with self.sessions() as session:
            rows = list(await session.scalars(select(MediaPolicy)))
            policies = {kind: "all" for kind in MEDIA_KINDS}
            policies.update({row.kind: row.access for row in rows if row.kind in MEDIA_KINDS})
            return policies

    async def toggle_media_access(self, admin_id: int, kind: str) -> dict[str, str]:
        """Media turining ruxsat rejimini almashtiradi."""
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
        """Shaxsiy havola kodi orqali foydalanuvchini topadi."""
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
        """Xabar so'rovchiga tegishli ekanini tekshirib qaytaradi."""
        message = await session.get(Message, message_id)
        if message is None or user_id not in (message.sender_id, message.recipient_id):
            raise BotError("err_message")
        return message

    async def get_message(self, user_id: int, message_id: str) -> Message:
        """Faqat ishtirokchiga tegishli xabarni qaytaradi."""
        async with self.sessions() as session:
            return await self._owned(session, user_id, message_id)

    async def identity_mode(self, user_id: int) -> bool:
        """Barcha xabarlar uchun joriy ism ulashish tanlovini o'qiydi."""
        async with self.sessions() as session:
            row = await session.get(IdentityVisibility, user_id)
            return True if row is None else bool(row.share_name)

    async def set_identity_mode(self, user_id: int, share_name: bool) -> None:
        """Eski va yangi xabarlar uchun ism ulashish tanlovini saqlaydi."""
        await self.register(user_id)
        async with self._write_lock, self.sessions.begin() as session:
            row = await session.get(IdentityVisibility, user_id)
            if row:
                row.share_name = share_name
            else:
                session.add(IdentityVisibility(user_id=user_id, share_name=share_name))

    async def send(self, sender_id: int, recipient_id: int, body: str,
                   media_kind: str | None = None, file_id: str | None = None,
                   is_reply: bool = False) -> Message:
        """Ruxsat, blok va limitlarni tekshirib anonim xabarni saqlaydi."""
        body = body.strip()
        if media_kind is None:
            if not body or len(body) > MAX_TEXT or file_id:
                raise BotError("err_text")
        elif (media_kind not in MEDIA_FEATURES or not file_id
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
            await self._require_feature(session, sender_id, MEDIA_FEATURES.get(media_kind, "text"))
            if is_reply:
                await self._require_feature(session, sender_id, "reply")
            if not await session.get(User, sender_id) or not await session.get(User, recipient_id):
                raise BotError("err_user")
            blocked = await session.scalar(select(Block.owner_id).where(or_(
                (Block.owner_id == recipient_id) & (Block.blocked_id == sender_id),
                (Block.owner_id == sender_id) & (Block.blocked_id == recipient_id),
            )).limit(1))
            if blocked is not None:
                raise BotError("err_blocked")
            await self.moderation.check_daily(session, sender_id)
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
            if media_kind:
                message.media = Media(kind=media_kind, file_id=file_id)
            session.add(message)
            await session.flush()
            return message

    async def initialize_credits(self) -> None:
        """Yangilanishdan oldingi faol obunalarni bugundan hisobga oladi."""
        async with self._write_lock, self.sessions.begin() as session:
            now = utc_now()
            limit = await daily_limit(session)
            profiles = await session.scalars(select(PremiumProfile).where(PremiumProfile.expires_at > now))
            for profile in profiles:
                await settle(session, profile.user_id, profile.expires_at, now, limit)

    async def credits(self, user_id: int) -> tuple[int, int]:
        """Joriy kredit balansi va kunlik limitni qaytaradi."""
        async with self._write_lock, self.sessions.begin() as session:
            wallet, limit = await credit_status(session, user_id)
            return wallet.balance, limit

    async def credit_limit(self, admin_id: int, value: int | None = None) -> int:
        """Admin uchun kredit limitini o'qiydi yoki yangilaydi."""
        if not self.is_admin(admin_id):
            raise BotError("err_admin")
        async with self._write_lock, self.sessions.begin() as session:
            if value is not None:
                await set_limit(session, value)
            return await daily_limit(session)

    async def record_delivery(self, recipient_id: int, telegram_message_id: int, message_id: str) -> None:
        """Telegram xabari identifikatorini ichki xabar bilan bog'laydi."""
        async with self._write_lock, self.sessions.begin() as session:
            message = await self._owned(session, recipient_id, message_id)
            if message.recipient_id != recipient_id:
                raise BotError("err_message")
            dialect = session.bind.dialect.name if session.bind else ""
            values = {
                "chat_id": recipient_id,
                "telegram_message_id": telegram_message_id,
                "message_id": message_id,
            }
            if dialect == "sqlite":
                stmt = sqlite_insert(DeliveredMessage).values(**values).on_conflict_do_nothing()
                await session.execute(stmt)
            elif dialect == "postgresql":
                stmt = pg_insert(DeliveredMessage).values(**values).on_conflict_do_nothing()
                await session.execute(stmt)
            else:
                existing = await session.get(DeliveredMessage, (recipient_id, telegram_message_id))
                if existing is None:
                    session.add(DeliveredMessage(**values))

    async def delivery_message_id(self, recipient_id: int, telegram_message_id: int) -> str | None:
        """Telegram xabariga mos ichki identifikatorni topadi."""
        async with self.sessions() as session:
            row = await session.get(DeliveredMessage, (recipient_id, telegram_message_id))
            return row.message_id if row else None

    async def _identity_access(self, session: AsyncSession, recipient_id: int, message_id: str, source: str):
        """Ism ulashish roziligi, ruxsat va kreditni tekshiradi."""
        message = await self._owned(session, recipient_id, message_id)
        if message.recipient_id != recipient_id:
            raise BotError("err_message")
        if source not in ("new", "old"):
            raise BotError("err_feature")
        epoch = await session.get(NameFeatureEpoch, 1)
        if not epoch:
            raise BotError("err_feature")
        category = "name_old" if message.created_at < epoch.started_at else "name_new"
        await self._require_feature(session, recipient_id, category)
        wallet, limit = await credit_status(session, recipient_id)
        # Xabarning yoshidan qat'i nazar, yuboruvchining hozirgi tanlovi amal qiladi.
        visibility = await session.get(IdentityVisibility, message.sender_id)
        shared = True if visibility is None else bool(visibility.share_name)
        if not shared:
            return message, wallet, limit, None, False
        view = await session.get(IdentityView, message_id)
        if not view and limit != -1 and wallet.balance < 1:
            raise BotError("err_credit_empty")
        return message, wallet, limit, view, True

    async def open_identity(self, recipient_id: int, message_id: str, source: str = "new", *,
                            resolve_name: Callable[[int], Awaitable[str | None]]) -> IdentityResult:
        """Ruxsatni tekshirib joriy ismni oladi va zarur bo'lsa kredit sarflaydi."""
        async with self._write_lock, self.sessions.begin() as session:
            message, _, _, _, shared = await self._identity_access(session, recipient_id, message_id, source)
            if not shared:
                return IdentityResult("private")
            sender_id = message.sender_id

        current_name = await resolve_name(sender_id)
        name = " ".join(current_name.split())[:128] if current_name else ""
        if not name:
            raise BotError("err_name_unavailable")

        async with self._write_lock, self.sessions.begin() as session:
            _, wallet, limit, view, shared = await self._identity_access(session, recipient_id, message_id, source)
            if not shared:
                return IdentityResult("private")
            if not view:
                if limit != -1:
                    wallet.balance -= 1
                session.add(IdentityView(message_id=message_id, recipient_id=recipient_id))
            return IdentityResult("name", name)

    async def block(self, user_id: int, message_id: str) -> None:
        """Xabar asosida boshqa foydalanuvchini bloklaydi."""
        async with self._write_lock, self.sessions.begin() as session:
            await self._require_feature(session, user_id, "block")
            message = await self._owned(session, user_id, message_id)
            other = message.recipient_id if message.sender_id == user_id else message.sender_id
            if not await session.get(Block, (user_id, other)):
                block = Block(owner_id=user_id, blocked_id=other)
                session.add(block)
                await session.flush()
                session.add(BlockEvidence(block_id=block.id, message_id=message.id))

    async def get_block(self, user_id: int, block_id: str) -> Block:
        """Foydalanuvchiga tegishli blok tafsilotlarini topadi."""
        async with self.sessions() as session:
            block = await session.scalar(select(Block).where(Block.owner_id == user_id, Block.id == block_id))
            if not block:
                raise BotError("err_block")
            return block

    async def blocks(self, user_id: int, page: int) -> tuple[list[Block], bool]:
        """Bloklanganlar ro'yxatini sahifalab qaytaradi."""
        if not 0 <= page <= 1_000_000:
            raise BotError("err_page")
        async with self.sessions() as session:
            rows = list(await session.scalars(
                select(Block)
                .where(Block.owner_id == user_id)
                .order_by(Block.created_at.desc(), Block.id.desc())
                .offset(page * PAGE_SIZE)
                .limit(PAGE_SIZE + 1)
            ))
            return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE

    async def unblock(self, user_id: int, block_id: str) -> None:
        """Foydalanuvchining blok yozuvini o'chiradi."""
        async with self._write_lock, self.sessions.begin() as session:
            block = await session.scalar(select(Block).where(
                Block.owner_id == user_id, Block.id == block_id
            ))
            if block is None:
                raise BotError("err_block")
            await session.delete(block)

    async def report(self, user_id: int, message_id: str) -> None:
        """Qabul qiluvchining xabar ustidan shikoyatini saqlaydi."""
        async with self._write_lock, self.sessions.begin() as session:
            message = await self._owned(session, user_id, message_id)
            if message.recipient_id != user_id:
                raise BotError("err_report")
            if await session.get(Report, (message_id, user_id)):
                raise BotError("err_report_exists")
            session.add(Report(message_id=message_id, reporter_id=user_id))
