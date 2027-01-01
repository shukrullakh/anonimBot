"""Saqlanadigan ma’lumotlar. Telegram ID faqat ichki foydalanish uchun."""

from datetime import datetime, timezone
from secrets import token_urlsafe
from uuid import uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    link_code: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, default=lambda: token_urlsafe(18)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_recipient_created", "recipient_id", "created_at"),
        Index("ix_messages_sender_created", "sender_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    media: Mapped["Media | None"] = relationship(lazy="selectin", uselist=False, cascade="all, delete-orphan")
    identity: Mapped["MessageIdentity | None"] = relationship(lazy="selectin", uselist=False, cascade="all, delete-orphan")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Block(Base):
    __tablename__ = "blocks"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    blocked_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(32), unique=True, default=lambda: uuid4().hex)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Report(Base):
    __tablename__ = "reports"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class UserPreference(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), nullable=False)


class Media(Base):
    __tablename__ = "message_media"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    file_id: Mapped[str] = mapped_column(Text, nullable=False)


class AppSettings(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    media_enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    maintenance: Mapped[bool] = mapped_column(default=False, nullable=False)
    rate_limit: Mapped[int] = mapped_column(default=5, nullable=False)


class PremiumProfile(Base):
    __tablename__ = "premium_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), primary_key=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    username: Mapped[str | None] = mapped_column(String(20), unique=True)


class PremiumRequest(Base):
    __tablename__ = "premium_requests"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False, index=True)
    order: Mapped["PremiumOrder | None"] = relationship(lazy="selectin", uselist=False, cascade="all, delete-orphan")
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class UsernameReservation(Base):
    __tablename__ = "username_reservations"

    username: Mapped[str] = mapped_column(String(20), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)


class PremiumPlan(Base):
    __tablename__ = "premium_plans"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    days: Mapped[int] = mapped_column(nullable=False)
    price_uzs: Mapped[int | None] = mapped_column(BigInteger)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    revision: Mapped[int] = mapped_column(default=1, nullable=False)
    stars_price: Mapped["StarsPrice | None"] = relationship(lazy="selectin", uselist=False)


class PremiumOrder(Base):
    __tablename__ = "premium_orders"

    request_id: Mapped[str] = mapped_column(ForeignKey("premium_requests.id"), primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("premium_plans.id"), nullable=False)
    days: Mapped[int] = mapped_column(nullable=False)
    price_uzs: Mapped[int | None] = mapped_column(BigInteger)


class StarsPrice(Base):
    __tablename__ = "stars_prices"

    plan_id: Mapped[int] = mapped_column(ForeignKey("premium_plans.id"), primary_key=True)
    amount: Mapped[int] = mapped_column(nullable=False)


class StarPurchase(Base):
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
    __tablename__ = "payment_tickets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class MediaPolicy(Base):
    __tablename__ = "media_policies"

    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    access: Mapped[str] = mapped_column(String(12), nullable=False)


class MessageIdentity(Base):
    """Faqat yuboruvchi rozilik bergan ism saqlanadi."""
    __tablename__ = "message_identities"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), primary_key=True)
    first_name: Mapped[str | None] = mapped_column(String(128))


class PremiumGift(Base):
    __tablename__ = "premium_gifts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    admin_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id"), nullable=False)
    days: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
