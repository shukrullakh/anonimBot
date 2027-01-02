"""Telegram Stars uchun buyurtmalar va to‘lovni tasdiqlash."""

from datetime import timedelta

from sqlalchemy import select

from database.models import (
    PaymentTicket, PremiumPlan, PremiumProfile, StarPurchase, User, utc_now,
)
from services.errors import BotError
from services.admin import log_activation
from services.credits import extend_premium
from services.premium import PremiumService

CHECKOUT_WINDOW = timedelta(minutes=15)
PAYLOAD_PREFIX = "stars:"


class StarsService:
    """Telegram Stars xaridlari va to'lov yordamlarini boshqaradi."""
    def __init__(self, premium: PremiumService):
        """Obyekt uchun zarur bog'lanish va sozlamalarni tayyorlaydi."""
        self.premium = premium
        self.sessions = premium.sessions
        self.lock = premium.lock

    @staticmethod
    def purchase_id(payload: str) -> str | None:
        """To'lov yukidan xarid identifikatorini ajratadi."""
        if not payload.startswith(PAYLOAD_PREFIX):
            return None
        value = payload[len(PAYLOAD_PREFIX):]
        return value if len(value) == 32 and all(c in "0123456789abcdef" for c in value) else None

    async def create(self, user_id: int, plan_id: int, revision: int) -> StarPurchase:
        """Stars uchun tarif shartlari saqlangan xarid yaratadi."""
        await self.premium.ensure_plans()
        async with self.lock, self.sessions.begin() as session:
            if not await session.get(User, user_id):
                raise BotError("err_user")
            plan = await session.get(PremiumPlan, plan_id)
            if not plan or not plan.enabled or not plan.stars_price:
                raise BotError("err_plan")
            if plan.revision != revision:
                raise BotError("err_plan_changed")
            purchase = StarPurchase(user_id=user_id, plan_id=plan.id, days=plan.days,
                                    stars=plan.stars_price.amount, status="pending")
            session.add(purchase)
            await session.flush()
            return purchase

    async def checkout(self, user_id: int, payload: str, currency: str, amount: int) -> bool:
        """Stars to'lovi ma'lumotlarini tekshiradi."""
        purchase_id = self.purchase_id(payload)
        if not purchase_id or currency != "XTR":
            return False
        async with self.lock, self.sessions.begin() as session:
            purchase = await session.get(StarPurchase, purchase_id)
            if (not purchase or purchase.user_id != user_id or purchase.stars != amount
                    or purchase.status != "pending" or
                    purchase.created_at < utc_now() - CHECKOUT_WINDOW):
                return False
            purchase.status = "checkout"
            return True

    async def complete(self, user_id: int, payload: str, currency: str, amount: int,
                       charge_id: str) -> bool:
        """Tasdiqlangan to'lovni takroran faollashtirmasdan bajaradi."""
        purchase_id = self.purchase_id(payload)
        if not purchase_id or currency != "XTR" or not charge_id:
            raise BotError("err_payment")
        async with self.lock, self.sessions.begin() as session:
            purchase = await session.get(StarPurchase, purchase_id)
            if not purchase or purchase.user_id != user_id or purchase.stars != amount:
                raise BotError("err_payment")
            if purchase.status == "paid":
                if purchase.charge_id != charge_id:
                    raise BotError("err_payment")
                return False
            if purchase.status not in ("pending", "checkout"):
                raise BotError("err_payment")
            other = await session.scalar(select(StarPurchase.id).where(StarPurchase.charge_id == charge_id))
            if other:
                raise BotError("err_payment")
            profile = await session.get(PremiumProfile, user_id)
            if profile is None:
                profile = PremiumProfile(user_id=user_id)
                session.add(profile)
            await extend_premium(session, profile, purchase.days)
            log_activation(session, "stars:" + purchase.id, user_id, purchase.days, "stars")
            purchase.charge_id = charge_id
            purchase.status = "paid"
            await session.flush()
            return True

    async def ticket(self, user_id: int, body: str) -> str:
        """To'lov bo'yicha yordam murojaatini saqlaydi."""
        body = body.strip()
        if not 1 <= len(body) <= 2000:
            raise BotError("err_support_text")
        async with self.lock, self.sessions.begin() as session:
            if not await session.get(User, user_id):
                raise BotError("err_user")
            ticket = PaymentTicket(user_id=user_id, body=body)
            session.add(ticket)
            await session.flush()
            return ticket.id

    async def ticket_owner(self, admin_id: int, ticket_id: str) -> int:
        """Murojaatga javob berish huquqini tekshirib egasini topadi."""
        self.premium._admin(admin_id)
        async with self.sessions() as session:
            ticket = await session.get(PaymentTicket, ticket_id)
            if not ticket:
                raise BotError("err_ticket")
            return ticket.user_id
