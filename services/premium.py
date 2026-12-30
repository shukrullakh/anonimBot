"""Premium obunalar va noyob shaxsiy havola nomlari."""

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import PremiumProfile, PremiumRequest, UsernameReservation, User, utc_now
from services.errors import BotError

PREMIUM_DAYS = 30
REQUEST_PAGE_SIZE = 5
USERNAME_PATTERN = re.compile(r"[a-z][a-z0-9_]{4,19}\Z")
RESERVED = frozenset({"admin", "administrator", "support", "anonimbot", "telegram",
                      "moderator", "premium", "official"})


@dataclass(frozen=True)
class PremiumStatus:
    active: bool
    expires_at: datetime | None
    username: str | None
    request_status: str | None
    request_id: str | None


class PremiumService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], admin_ids: frozenset[int],
                 write_lock: asyncio.Lock) -> None:
        self.sessions = sessions
        self.admin_ids = admin_ids
        self.lock = write_lock

    async def status(self, user_id: int) -> PremiumStatus:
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
        if not (await self.status(user_id)).active:
            raise BotError("err_premium")

    async def request(self, user_id: int) -> None:
        async with self.lock, self.sessions.begin() as session:
            if not await session.get(User, user_id):
                raise BotError("err_user")
            profile = await session.get(PremiumProfile, user_id)
            if profile and profile.expires_at and profile.expires_at > utc_now():
                raise BotError("err_already_premium")
            pending = await session.scalar(select(PremiumRequest.id).where(
                PremiumRequest.user_id == user_id, PremiumRequest.status == "pending"
            ).limit(1))
            if pending:
                raise BotError("err_pending")
            session.add(PremiumRequest(user_id=user_id, status="pending"))

    async def requests(self, admin_id: int, page: int) -> tuple[list[PremiumRequest], bool]:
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
        if admin_id not in self.admin_ids:
            raise BotError("err_admin")

    async def review(self, admin_id: int, request_id: str, approve: bool) -> int:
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
                now = utc_now()
                base = max(now, profile.expires_at) if profile.expires_at else now
                profile.expires_at = base + timedelta(days=PREMIUM_DAYS)
            request.status = "approved" if approve else "rejected"
            return request.user_id

    async def set_username(self, user_id: int, value: str) -> str:
        username = value.strip().removeprefix("@").lower()
        if not USERNAME_PATTERN.fullmatch(username) or username in RESERVED:
            raise BotError("err_username")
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
        status = await self.status(user.telegram_id)
        # A previously shared username link continues to work after expiry.
        return f"u_{status.username}" if status.username else user.link_code

    async def resolve_username(self, username: str) -> User | None:
        if not USERNAME_PATTERN.fullmatch(username):
            return None
        async with self.sessions() as session:
            return await session.scalar(select(User).join(
                PremiumProfile, PremiumProfile.user_id == User.telegram_id
            ).where(PremiumProfile.username == username))
