"""Saqlanadigan ma’lumotlar. Telegram ID faqat ichki foydalanish uchun."""

from datetime import datetime, timezone
from secrets import token_urlsafe
from uuid import uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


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
