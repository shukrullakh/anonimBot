"""Kunlik ism ko‘rish kreditlari. Barcha vaqtlar UTC bo‘yicha."""
from datetime import datetime, time, timedelta

from sqlalchemy import func, select

from database.models import CreditSettings, CreditWallet, IdentityView, PremiumProfile, utc_now
from services.errors import BotError

LIMITS = (1, 3, 5, -1)


async def daily_limit(session) -> int:
    """Amaldagi kunlik kredit limitini qaytaradi."""
    row = await session.get(CreditSettings, 1)
    return row.daily_limit if row else 1


async def remaining_today(session, user_id, limit, now):
    """Bugun ishlatilgan kreditlarni hisobga olib qoldiqni topadi."""
    if limit == -1:
        return 0
    start = datetime.combine(now.date(), time.min)
    used = await session.scalar(select(func.count()).select_from(IdentityView).where(
        IdentityView.recipient_id == user_id, IdentityView.viewed_at >= start,
        IdentityView.viewed_at < start + timedelta(days=1)))
    return max(0, limit - used)


async def settle(session, user_id, expires_at, now=None, limit=None):
    """Kunlik balans UTC bo‘yicha tiklanadi. Kreditlar yig‘ilmaydi."""
    now = now or utc_now()
    limit = await daily_limit(session) if limit is None else limit
    wallet = await session.get(CreditWallet, user_id)
    if not expires_at:
        return wallet
    today = now.date()
    eligible_day = min(today, (expires_at - timedelta(microseconds=1)).date())
    if wallet is None:
        if expires_at <= now:
            return None
        wallet = CreditWallet(user_id=user_id, balance=await remaining_today(session, user_id, limit, now),
                              last_day=today)
        session.add(wallet)
    elif eligible_day > wallet.last_day:
        wallet.balance = (await remaining_today(session, user_id, limit, now)
                          if eligible_day == today else 0)
        wallet.last_day = eligible_day
    elif wallet.last_day == today:
        # Avvalgi yig‘iladigan tizimdan qolgan ortiqcha balansni ham cheklaydi.
        wallet.balance = min(wallet.balance, await remaining_today(session, user_id, limit, now))
    return wallet


async def extend_premium(session, profile, days):
    """Premium muddatini boshlaydi yoki uzaytiradi."""
    now = utc_now()
    old_expiry = profile.expires_at
    wallet = await settle(session, profile.user_id, old_expiry, now)
    if old_expiry and old_expiry > now:
        profile.expires_at = old_expiry + timedelta(days=days)
    else:
        profile.expires_at = now + timedelta(days=days)
        limit = await daily_limit(session)
        if wallet is None:
            session.add(CreditWallet(user_id=profile.user_id,
                                     balance=await remaining_today(session, profile.user_id, limit, now),
                                     last_day=now.date()))
        elif wallet.last_day < now.date():
            wallet.balance = await remaining_today(session, profile.user_id, limit, now)
            wallet.last_day = now.date()


async def credit_status(session, user_id):
    """Faol Premium va kredit balansini tekshiradi."""
    profile = await session.get(PremiumProfile, user_id)
    if not profile or not profile.expires_at or profile.expires_at <= utc_now():
        raise BotError("err_premium")
    limit = await daily_limit(session)
    wallet = await settle(session, user_id, profile.expires_at, limit=limit)
    return wallet, limit


async def set_limit(session, value):
    """Kunlik kredit limitini yangilab balanslarni moslaydi."""
    if value not in LIMITS:
        raise BotError("err_credit_limit")
    previous = await daily_limit(session)
    # Yangi limit bugundan kuchga kiradi. Bugungi ochilgan ismlar qayta berilmaydi.
    profiles = list(await session.scalars(select(PremiumProfile)))
    now = utc_now()
    for profile in profiles:
        wallet = await settle(session, profile.user_id, profile.expires_at, now, previous)
        if profile.expires_at and profile.expires_at > now and wallet:
            wallet.balance = await remaining_today(session, profile.user_id, value, now)
            wallet.last_day = now.date()
    row = await session.get(CreditSettings, 1)
    if row:
        row.daily_limit = value
    else:
        session.add(CreditSettings(id=1, daily_limit=value))
