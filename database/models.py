"""Saqlanadigan ma’lumotlar. Telegram ID faqat ichki foydalanish uchun."""

from datetime import date, datetime, timezone
from secrets import token_urlsafe
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Index, String, Text, true
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """UTC vaqtini bazada saqlash uchun vaqt zonasisiz qaytaradi."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """SQLAlchemy modellari uchun umumiy asos."""
    pass


class User(Base):
    """Telegram foydalanuvchisi va uning shaxsiy havola kodini saqlaydi."""
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    link_code: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, default=lambda: token_urlsafe(18)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Message(Base):
    """Anonim xabar matni, ichki ishtirokchilar va yuborilgan vaqtni saqlaydi."""
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_recipient_created", "recipient_id", "created_at"),
        Index("ix_messages_sender_created", "sender_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    # Telegram ID lar faqat ichki tekshiruvlar uchun ishlatiladi.
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    media: Mapped["Media | None"] = relationship(lazy="selectin", uselist=False, cascade="all, delete-orphan")
    identity: Mapped["MessageIdentity | None"] = relationship(lazy="selectin", uselist=False, cascade="all, delete-orphan")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Block(Base):
    """Foydalanuvchi kimni bloklaganini qayd etadi."""
    __tablename__ = "blocks"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    blocked_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(32), unique=True, default=lambda: uuid4().hex)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    evidence: Mapped["BlockEvidence | None"] = relationship(lazy="selectin", uselist=False,
                                                             cascade="all, delete-orphan")


class Report(Base):
    """Xabar ustidan yuborilgan shikoyatni saqlaydi."""
    __tablename__ = "reports"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class UserPreference(Base):
    """Foydalanuvchining bot tilini saqlaydi."""
    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), nullable=False)


class Media(Base):
    """Xabarga biriktirilgan Telegram faylining identifikatori va turini saqlaydi."""
    __tablename__ = "message_media"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    # Faylning o'zi bazaga yuklanmaydi, Telegram identifikatori saqlanadi.
    file_id: Mapped[str] = mapped_column(Text, nullable=False)


class AppSettings(Base):
    """Botning umumiy boshqaruv sozlamalarini saqlaydi."""
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    media_enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    maintenance: Mapped[bool] = mapped_column(default=False, nullable=False)
    rate_limit: Mapped[int] = mapped_column(default=5, nullable=False)


class PremiumProfile(Base):
    """Premium muddati va tanlangan shaxsiy nomni saqlaydi."""
    __tablename__ = "premium_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    username: Mapped[str | None] = mapped_column(String(20), unique=True)


class PremiumRequest(Base):
    """Admin tasdig'ini kutayotgan Premium so'rovini qayd etadi."""
    __tablename__ = "premium_requests"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False, index=True)
    order: Mapped["PremiumOrder | None"] = relationship(lazy="selectin", uselist=False, cascade="all, delete-orphan")
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class UsernameReservation(Base):
    """Shaxsiy havola nomining boshqa foydalanuvchiga berilishini oldini oladi."""
    __tablename__ = "username_reservations"

    username: Mapped[str] = mapped_column(String(20), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)


class PremiumPlan(Base):
    """Premium tarifining muddati, narxi va holatini saqlaydi."""
    __tablename__ = "premium_plans"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    days: Mapped[int] = mapped_column(nullable=False)
    price_uzs: Mapped[int | None] = mapped_column(BigInteger)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    revision: Mapped[int] = mapped_column(default=1, nullable=False)
    stars_price: Mapped["StarsPrice | None"] = relationship(lazy="selectin", uselist=False)


class PremiumOrder(Base):
    """So'rov paytidagi tarif shartlarini alohida saqlaydi."""
    __tablename__ = "premium_orders"

    request_id: Mapped[str] = mapped_column(ForeignKey("premium_requests.id"), primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("premium_plans.id"), nullable=False)
    days: Mapped[int] = mapped_column(nullable=False)
    price_uzs: Mapped[int | None] = mapped_column(BigInteger)


class StarsPrice(Base):
    """Tarifning Telegram Stars narxini saqlaydi."""
    __tablename__ = "stars_prices"

    plan_id: Mapped[int] = mapped_column(ForeignKey("premium_plans.id"), primary_key=True)
    amount: Mapped[int] = mapped_column(nullable=False)


class StarPurchase(Base):
    """Stars xaridi va to'lov holatini qayd etadi."""
    __tablename__ = "star_purchases"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False, index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("premium_plans.id"), nullable=False)
    days: Mapped[int] = mapped_column(nullable=False)
    stars: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    charge_id: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class PaymentTicket(Base):
    """To'lov bo'yicha yordam murojaatini saqlaydi."""
    __tablename__ = "payment_tickets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class MediaPolicy(Base):
    """Media turini kimlar yubora olishini belgilaydi."""
    __tablename__ = "media_policies"

    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    access: Mapped[str] = mapped_column(String(12), nullable=False)


class MessageIdentity(Base):
    """Faqat yuboruvchi rozilik bergan ism saqlanadi."""
    __tablename__ = "message_identities"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    first_name: Mapped[str | None] = mapped_column(String(128))


class PremiumGift(Base):
    """Admin bergan Premium sovg'asini qayd etadi."""
    __tablename__ = "premium_gifts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    admin_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    days: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class CreditSettings(Base):
    """Kunlik ism ko'rish kreditlari limitini saqlaydi."""
    __tablename__ = "credit_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    daily_limit: Mapped[int] = mapped_column(default=1, nullable=False)


class CreditWallet(Base):
    """Foydalanuvchining kredit balansi va oxirgi hisoblangan kunini saqlaydi."""
    __tablename__ = "credit_wallets"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    balance: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_day: Mapped[date] = mapped_column(Date, nullable=False)


class IdentityView(Base):
    """Xabar muallifi birinchi marta qachon ko'rilganini qayd etadi."""
    __tablename__ = "identity_views"
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    viewed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class IdentityPermission(Base):
    """Eski ism ulashish so'rovining tasdiqlash holatini saqlaydi."""
    __tablename__ = "identity_permissions"
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class IdentityMode(Base):
    """Avvalgi, faqat kelgusi xabarlarga tegishli tanlovlar."""
    __tablename__ = "identity_modes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    share_name: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )


class IdentityVisibility(Base):
    """Barcha eski va yangi xabarlar uchun joriy ism ko'rish ruxsati."""
    __tablename__ = "identity_visibility"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    share_name: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )


class DeliveredMessage(Base):
    """Telegram chatidagi xabarni ichki xabar bilan bog‘laydi."""
    __tablename__ = "delivered_messages"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    telegram_message_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), nullable=False)


class UserActivity(Base):
    """Foydalanuvchi botda oxirgi marta faol bo'lgan vaqtni saqlaydi."""
    __tablename__ = "user_activity"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class PremiumEvent(Base):
    """Premium faollashuvi manbasi va muddatini qayd etadi."""
    __tablename__ = "premium_events"
    reference: Mapped[str] = mapped_column(String(48), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False, index=True)
    days: Mapped[int] = mapped_column(nullable=False)
    source: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)


class NameFeatureEpoch(Base):
    """Yangi va eski xabarlar siyosati boshlangan vaqt."""
    __tablename__ = "name_feature_epoch"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Shu vaqtdan oldingi xabarlar eski siyosat bo'yicha tekshiriladi.
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)


class BlockEvidence(Base):
    """Bloklashga sabab bo‘lgan aniq xabar."""
    __tablename__ = "block_evidence"
    block_id: Mapped[str] = mapped_column(ForeignKey("blocks.id"), primary_key=True)
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), nullable=False)
    message: Mapped["Message"] = relationship(lazy="selectin")


class ModerationReview(Base):
    """Shikoyat bo'yicha admin qarorini saqlaydi."""
    __tablename__ = "moderation_reviews"
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    admin_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Sanction(Base):
    """Shikoyat asosida berilgan kunlik cheklov va uning muddatini saqlaydi."""
    __tablename__ = "sanctions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False, index=True)
    admin_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    report_message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), unique=True, nullable=False)
    # Cheklov muddati tugaguncha kunlik yuborish sonini belgilaydi.
    daily_limit: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
