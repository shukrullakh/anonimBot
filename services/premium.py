"""Premium obunalar va noyob shaxsiy havola nomlari."""

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import PremiumGift, PremiumOrder, PremiumPlan, PremiumProfile, PremiumRequest, StarsPrice, UsernameReservation, User, utc_now
from services.errors import BotError
from services.admin import log_activation
from services.credits import extend_premium

PREMIUM_DAYS = 30
DEFAULT_PLANS = (1, 3, 7, 30)
DEFAULT_STARS = {days: days * 10 for days in DEFAULT_PLANS}
REQUEST_PAGE_SIZE = 5
USERNAME_PATTERN = re.compile(r"[a-z][a-z0-9_]{4,19}\Z")
RESERVED = frozenset({"admin", "administrator", "support", "anonimbot", "telegram",
                      "moderator", "premium", "official"})


@dataclass(frozen=True)
class PremiumStatus:
    """Premium muddati va shaxsiy nom holatini ifodalaydi."""
    active: bool
    expires_at: datetime | None
    username: str | None
    request_status: str | None
    request_id: str | None


class PremiumService:
    """Premium tariflari, so'rovlar va sovg'alarni boshqaradi."""
    def __init__(self, sessions: async_sessionmaker[AsyncSession], admin_ids: frozenset[int],
                 write_lock: asyncio.Lock) -> None:
        """Obyekt uchun zarur bog'lanish va sozlamalarni tayyorlaydi."""
        self.sessions = sessions
        self.admin_ids = admin_ids
        self.lock = write_lock

    async def status(self, user_id: int) -> PremiumStatus:
        """Foydalanuvchining Premium holatini qaytaradi."""
        async with self.sessions() as session:
            profile = await session.get(PremiumProfile, user_id)
            request = await session.scalar(select(PremiumRequest).where(
                PremiumRequest.user_id == user_id
            ).order_by(PremiumRequest.created_at.desc(), PremiumRequest.id.desc()).limit(1))
            expires = profile.expires_at if profile else None
            return PremiumStatus(bool(expires and expires > utc_now()), expires,
                                 profile.username if profile else None,
                                 request.status if request else None, request.id if request else None)

    async def require(self, user_id: int) -> None:
        """Faol Premium huquqini tekshiradi."""
        if not (await self.status(user_id)).active:
            raise BotError("err_premium")

    async def ensure_plans(self) -> None:
        """Boshlang'ich tariflar mavjudligini ta'minlaydi."""
        async with self.lock, self.sessions.begin() as session:
            for days in DEFAULT_PLANS:
                if await session.get(PremiumPlan, days) is None:
                    session.add(PremiumPlan(id=days, days=days, enabled=True, revision=1))
                    await session.flush()
                    session.add(StarsPrice(plan_id=days, amount=DEFAULT_STARS[days]))

    async def plans(self, admin_id: int | None = None) -> list[PremiumPlan]:
        """Ruxsatga mos tariflar ro'yxatini qaytaradi."""
        if admin_id is not None:
            self._admin(admin_id)
        await self.ensure_plans()
        async with self.sessions() as session:
            query = select(PremiumPlan).order_by(PremiumPlan.id)
            if admin_id is None:
                query = query.where(PremiumPlan.enabled.is_(True))
            return list(await session.scalars(query))

    async def plan(self, plan_id: int) -> PremiumPlan:
        """Tanlangan tarifni topadi."""
        await self.ensure_plans()
        async with self.sessions() as session:
            plan = await session.get(PremiumPlan, plan_id)
            if not plan:
                raise BotError("err_plan")
            return plan

    async def update_plan(self, admin_id: int, plan_id: int, field: str,
                          value: int | None = None) -> None:
        """Admin ruxsati bilan tarifni yangilaydi."""
        self._admin(admin_id)
        await self.ensure_plans()
        async with self.lock, self.sessions.begin() as session:
            plan = await session.get(PremiumPlan, plan_id)
            if not plan:
                raise BotError("err_plan")
            if field == "toggle":
                plan.enabled = not plan.enabled
            elif field == "days" and value is not None and 1 <= value <= 3650:
                plan.days = value
            elif field == "price" and (value is None or 0 <= value <= 1_000_000_000_000):
                plan.price_uzs = value  # Legacy records
            elif field == "stars" and (value is None or 1 <= value <= 1_000_000):
                if value is None:
                    if plan.stars_price:
                        await session.delete(plan.stars_price)
                elif plan.stars_price:
                    plan.stars_price.amount = value
                else:
                    session.add(StarsPrice(plan_id=plan.id, amount=value))
            else:
                raise BotError("err_plan_value")
            plan.revision += 1

    async def request(self, user_id: int, plan_id: int = 30, revision: int | None = None,
                      complimentary: bool = False) -> str:
        """Premium uchun admin tasdig'i so'rovini yaratadi."""
        await self.ensure_plans()
        async with self.lock, self.sessions.begin() as session:
            if not await session.get(User, user_id):
                raise BotError("err_user")
            plan = await session.get(PremiumPlan, plan_id)
            if not plan or not plan.enabled:
                raise BotError("err_plan")
            if revision is not None and revision != plan.revision:
                raise BotError("err_plan_changed")
            pending = await session.scalar(select(PremiumRequest.id).where(
                PremiumRequest.user_id == user_id, PremiumRequest.status == "pending"
            ).limit(1))
            if pending:
                raise BotError("err_pending")
            request = PremiumRequest(user_id=user_id, status="pending")
            session.add(request)
            await session.flush()
            session.add(PremiumOrder(request_id=request.id, plan_id=plan.id,
                                     days=plan.days, price_uzs=None if complimentary else plan.price_uzs))
            return request.id

    async def requests(self, admin_id: int, page: int) -> tuple[list[PremiumRequest], bool]:
        """Premium so'rovlarini sahifalab qaytaradi."""
        self._admin(admin_id)
        if not 0 <= page <= 1_000_000:
            raise BotError("err_page")
        async with self.sessions() as session:
            rows = list(await session.scalars(select(PremiumRequest).where(
                PremiumRequest.status == "pending"
            ).order_by(PremiumRequest.created_at, PremiumRequest.id)
                .offset(page * REQUEST_PAGE_SIZE).limit(REQUEST_PAGE_SIZE + 1)))
            return rows[:REQUEST_PAGE_SIZE], len(rows) > REQUEST_PAGE_SIZE

    def _admin(self, admin_id: int) -> None:
        """Premium boshqaruvi uchun admin huquqini tekshiradi."""
        if admin_id not in self.admin_ids:
            raise BotError("err_admin")

    async def review(self, admin_id: int, request_id: str, approve: bool) -> int:
        """Premium so'rovini tasdiqlaydi yoki rad etadi."""
        self._admin(admin_id)
        async with self.lock, self.sessions.begin() as session:
            request = await session.get(PremiumRequest, request_id)
            if not request or request.status != "pending":
                raise BotError("err_request")
            if approve:
                profile = await session.get(PremiumProfile, request.user_id)
                if profile is None:
                    profile = PremiumProfile(user_id=request.user_id)
                    session.add(profile)
                days = request.order.days if request.order else PREMIUM_DAYS
                await extend_premium(session, profile, days)
                source = "card" if request.order and request.order.price_uzs is not None else "admin"
                log_activation(session, "request:" + request.id, request.user_id, days, source)
            request.status = "approved" if approve else "rejected"
            return request.user_id

    async def gift(self, admin_id: int, recipient_id: int, days: int) -> datetime:
        """Admin nomidan Premium sovg'asini faollashtiradi."""
        self._admin(admin_id)
        if days not in (1, 7, 30):
            raise BotError("err_plan")
        async with self.lock, self.sessions.begin() as session:
            if not 0 < recipient_id < 2**63:
                raise BotError("err_user")
            if not await session.get(User, recipient_id):
                session.add(User(telegram_id=recipient_id))
                await session.flush()
            profile = await session.get(PremiumProfile, recipient_id)
            if profile is None:
                profile = PremiumProfile(user_id=recipient_id)
                session.add(profile)
            await extend_premium(session, profile, days)
            gift = PremiumGift(admin_id=admin_id, recipient_id=recipient_id, days=days)
            session.add(gift)
            await session.flush()
            log_activation(session, "gift:" + gift.id, recipient_id, days, "gift")
            return profile.expires_at

    async def set_username(self, user_id: int, value: str) -> str:
        """Shaxsiy nomning band emasligini tekshirib saqlaydi."""
        username = value.strip().removeprefix("@").lower()
        if not USERNAME_PATTERN.fullmatch(username) or username in RESERVED:
            raise BotError("err_username")
        if username.startswith("u_"):
            raise BotError("err_username_prefix")
        try:
            async with self.lock, self.sessions.begin() as session:
                profile = await session.get(PremiumProfile, user_id)
                if not profile or not profile.expires_at or profile.expires_at <= utc_now():
                    raise BotError("err_premium")
                reservation = await session.get(UsernameReservation, username)
                if reservation and reservation.user_id != user_id:
                    raise BotError("err_username_taken")
                if reservation is None:
                    session.add(UsernameReservation(username=username, user_id=user_id))
                profile.username = username
                await session.flush()
                return username
        except IntegrityError:
            raise BotError("err_username_taken") from None

    async def link_payload(self, user: User) -> str:
        """Foydalanuvchining amaldagi havola kodini qaytaradi."""
        status = await self.status(user.telegram_id)
        # A previously shared username link continues to work after expiry.
        # The u_ namespace is reserved for links shared by older versions.
        if status.username and not status.username.startswith("u_"):
            return status.username
        return user.link_code

    async def resolve_username(self, username: str) -> User | None:
        """Shaxsiy nomga mos foydalanuvchini topadi."""
        if not USERNAME_PATTERN.fullmatch(username):
            return None
        async with self.sessions() as session:
            return await session.scalar(select(User).join(
                PremiumProfile, PremiumProfile.user_id == User.telegram_id
            ).where(PremiumProfile.username == username))
