"""Admin statistikasi va Premium faollashuvlari."""
from datetime import timedelta

from sqlalchemy import func, select

from database.models import (Message, PremiumEvent, PremiumGift, PremiumProfile, PremiumRequest,
                             StarPurchase, User, UserActivity, utc_now)
from services.errors import BotError

ADMIN_PAGE = 5


def log_activation(session, reference, user_id, days, source):
    """Premium faollashuvini tranzaksiyaga qo'shadi."""
    session.add(PremiumEvent(reference=reference, user_id=user_id, days=days, source=source))


class AdminService:
    """Admin statistikasi va foydalanuvchilar boshqaruvini ta'minlaydi."""
    def __init__(self, messaging):
        """Obyekt uchun zarur bog'lanish va sozlamalarni tayyorlaydi."""
        self.messaging = messaging
        self.sessions = messaging.sessions

    def check(self, admin_id):
        """Foydalanuvchining admin huquqini tekshiradi."""
        if not self.messaging.is_admin(admin_id):
            raise BotError("err_admin")

    async def touch(self, user_id):
        """Foydalanuvchining oxirgi faollik vaqtini yangilaydi."""
        async with self.messaging._write_lock, self.sessions.begin() as session:
            if not await session.get(User, user_id):
                return
            row = await session.get(UserActivity, user_id)
            now = utc_now()
            if row is None:
                session.add(UserActivity(user_id=user_id, last_seen=now))
            elif row.last_seen < now - timedelta(minutes=5):
                row.last_seen = now

    @staticmethod
    def _active_time():
        """Faollik bo'yicha so'rovda ishlatiladigan ustunni qaytaradi."""
        return UserActivity.last_seen

    async def counts(self, admin_id):
        """Jami, faol va Premium foydalanuvchilar sonini hisoblaydi."""
        self.check(admin_id)
        async with self.sessions() as session:
            total = await session.scalar(select(func.count()).select_from(User))
            active = await session.scalar(select(func.count()).select_from(User).outerjoin(
                UserActivity, UserActivity.user_id == User.telegram_id).where(
                self._active_time() >= utc_now() - timedelta(hours=24)))
            month = await session.scalar(select(func.count()).select_from(UserActivity).where(
                UserActivity.last_seen >= utc_now() - timedelta(days=30)))
            premium = await session.scalar(select(func.count()).select_from(PremiumProfile).where(
                PremiumProfile.expires_at > utc_now()))
            return total, active, month, premium

    async def users(self, admin_id, page=0, premium=False):
        """Foydalanuvchilar ro'yxatini sahifalab qaytaradi."""
        self.check(admin_id)
        if not 0 <= page <= 1_000_000:
            raise BotError("err_page")
        async with self.sessions() as session:
            query = select(User, PremiumProfile).outerjoin(PremiumProfile, PremiumProfile.user_id == User.telegram_id)
            query = query.outerjoin(UserActivity, UserActivity.user_id == User.telegram_id)
            if premium:
                query = query.where(PremiumProfile.expires_at > utc_now())
            else:
                query = query.where(self._active_time() >= utc_now() - timedelta(hours=24))
            rows = (await session.execute(query.order_by(self._active_time().desc(), User.telegram_id.desc())
                .offset(page * ADMIN_PAGE).limit(ADMIN_PAGE + 1))).all()
            return [(u.link_code, p.expires_at if p else None, u.telegram_id) for u, p in rows[:ADMIN_PAGE]], len(rows) > ADMIN_PAGE

    async def user(self, admin_id, code):
        """Shaxsiy havola kodi orqali foydalanuvchi tafsilotlarini topadi."""
        self.check(admin_id)
        async with self.sessions() as session:
            user = await session.scalar(select(User).where(User.link_code == code))
            if not user:
                raise BotError("err_user")
            profile = await session.get(PremiumProfile, user.telegram_id)
            activity = await session.get(UserActivity, user.telegram_id)
            return user.telegram_id, profile.expires_at if profile else None, (
                activity.last_seen if activity else None)

    async def gift(self, admin_id, code, days):
        """Admin nomidan Premium sovg'asini faollashtiradi."""
        user_id, _, _ = await self.user(admin_id, code)
        return await self.messaging.premium.gift(admin_id, user_id, days)

    async def transactions(self, admin_id, page=0):
        """Premium faollashuvlarini vaqt bo'yicha tartiblaydi."""
        self.check(admin_id)
        if not 0 <= page <= 1_000_000:
            raise BotError("err_page")
        # Eski yozuvlarda tasdiqlash vaqti yo‘q, buyurtma yaratilgan vaqti ishlatiladi.
        async with self.sessions() as session:
            events = {}
            for e in await session.scalars(select(PremiumEvent).order_by(PremiumEvent.created_at.desc())
                                           .limit((page + 1) * ADMIN_PAGE + 1)):
                events[e.reference] = (e.user_id, e.days, e.source, e.created_at, False)
            limit = (page + 1) * ADMIN_PAGE + 1
            for p in await session.scalars(select(StarPurchase).where(StarPurchase.status == "paid")
                                           .order_by(StarPurchase.created_at.desc()).limit(limit)):
                events.setdefault("stars:" + p.id, (p.user_id, p.days, "stars", p.created_at, True))
            for g in await session.scalars(select(PremiumGift).order_by(PremiumGift.created_at.desc()).limit(limit)):
                events.setdefault("gift:" + g.id, (g.recipient_id, g.days, "gift", g.created_at, True))
            for r in await session.scalars(select(PremiumRequest).where(PremiumRequest.status == "approved")
                                           .order_by(PremiumRequest.created_at.desc()).limit(limit)):
                source = "card" if r.order and r.order.price_uzs is not None else "admin"
                events.setdefault("request:" + r.id, (r.user_id, r.order.days if r.order else 30,
                                                      source, r.created_at, True))
            ordered = sorted(events.values(), key=lambda x: x[3], reverse=True)
            start = page * ADMIN_PAGE
            selected = ordered[start:start + ADMIN_PAGE]
            result = []
            for uid, days, source, when, legacy in selected:
                user = await session.get(User, uid)
                if user:
                    result.append((user.link_code, days, source, when, legacy, user.telegram_id))
            return result, len(ordered) > start + ADMIN_PAGE


    async def rank(self, user_id):
        """Yuborilgan va qabul qilingan xabarlar yig‘indisi bo‘yicha o‘rin."""
        async with self.sessions() as session:
            sent = await session.scalar(select(func.count()).select_from(Message).where(Message.sender_id == user_id))
            received = await session.scalar(select(func.count()).select_from(Message).where(Message.recipient_id == user_id))
            total = sent + received
            if not total:
                return None, sent, received
            activity = select(Message.sender_id.label("uid")).union_all(
                select(Message.recipient_id.label("uid"))).subquery()
            counts = select(activity.c.uid, func.count().label("n")).group_by(activity.c.uid).subquery()
            ahead = await session.scalar(select(func.count()).select_from(counts).where(counts.c.n > total))
            return ahead + 1, sent, received
