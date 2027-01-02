"""Shikoyatlarni ko‘rib chiqish va 7 kunlik cheklovlar."""
from datetime import datetime, time, timedelta

from sqlalchemy import func, select

from database.models import Message, ModerationReview, Report, Sanction, utc_now
from services.errors import BotError

DAILY_LIMITS = (0, 1, 10, 20)
REPORT_PAGE = 5
SANCTION_DAYS = 7


class ModerationService:
    """Shikoyatlar va yetti kunlik cheklovlarni boshqaradi."""
    def __init__(self, messaging):
        """Obyekt uchun zarur bog'lanish va sozlamalarni tayyorlaydi."""
        self.messaging = messaging
        self.sessions = messaging.sessions
        self.lock = messaging._write_lock

    def check(self, admin_id):
        """Foydalanuvchining admin huquqini tekshiradi."""
        if not self.messaging.is_admin(admin_id):
            raise BotError("err_admin")

    async def _report(self, session, message_id):
        """Shikoyat, unga tegishli xabar va qarorni topadi."""
        report = await session.scalar(select(Report).where(Report.message_id == message_id))
        if not report:
            raise BotError("err_report")
        message = await session.get(Message, message_id)
        if not message:
            raise BotError("err_message")
        review = await session.get(ModerationReview, message_id)
        return report, message, review

    async def detail(self, admin_id, message_id):
        """Admin uchun shikoyat tafsilotlarini qaytaradi."""
        self.check(admin_id)
        async with self.sessions() as session:
            report, message, review = await self._report(session, message_id)
            return report, message, review.status if review else "pending"

    async def pending(self, admin_id, page=0):
        """Ko'rib chiqilmagan shikoyatlarni sahifalaydi."""
        self.check(admin_id)
        if not 0 <= page <= 1_000_000:
            raise BotError("err_page")
        async with self.sessions() as session:
            rows = list(await session.scalars(select(Report).outerjoin(
                ModerationReview, ModerationReview.message_id == Report.message_id)
                .where(ModerationReview.message_id.is_(None))
                .order_by(Report.created_at.desc()).offset(page * REPORT_PAGE).limit(REPORT_PAGE + 1)))
            return rows[:REPORT_PAGE], len(rows) > REPORT_PAGE

    async def history(self, admin_id, user_id):
        """Foydalanuvchining oxirgi jazolarini qaytaradi."""
        self.check(admin_id)
        async with self.sessions() as session:
            return list(await session.scalars(select(Sanction).where(Sanction.user_id == user_id)
                        .order_by(Sanction.created_at.desc()).limit(10)))

    async def dismiss(self, admin_id, message_id):
        """Admin qarori bilan shikoyatni rad etadi."""
        self.check(admin_id)
        async with self.lock, self.sessions.begin() as session:
            _, _, review = await self._report(session, message_id)
            if review:
                raise BotError("err_request")
            session.add(ModerationReview(message_id=message_id, status="dismissed", admin_id=admin_id))

    async def apply(self, admin_id, message_id, limit):
        """Shikoyat asosida kunlik xabar cheklovini qo'llaydi."""
        self.check(admin_id)
        if limit not in DAILY_LIMITS:
            raise BotError("err_sanction")
        async with self.lock, self.sessions.begin() as session:
            _, message, review = await self._report(session, message_id)
            if review:
                raise BotError("err_request")
            now = utc_now()
            sanction = Sanction(user_id=message.sender_id, admin_id=admin_id,
                report_message_id=message_id, daily_limit=limit, created_at=now,
                expires_at=now + timedelta(days=SANCTION_DAYS))
            session.add(sanction)
            session.add(ModerationReview(message_id=message_id, status="actioned", admin_id=admin_id))
            return message.sender_id, sanction.expires_at

    @staticmethod
    async def check_daily(session, user_id):
        """Faol jazo bo'yicha kunlik yuborish limitini tekshiradi."""
        now = utc_now()
        sanction = await session.scalar(select(Sanction).where(
            Sanction.user_id == user_id, Sanction.expires_at > now)
            .order_by(Sanction.created_at.desc(), Sanction.id.desc()).limit(1))
        if not sanction:
            return
        start = datetime.combine(now.date(), time.min)
        count = await session.scalar(select(func.count()).select_from(Message).where(
            Message.sender_id == user_id, Message.created_at >= start))
        if count >= sanction.daily_limit:
            raise BotError("err_daily_sanction")
