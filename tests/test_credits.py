"""Modulning avtomatik sinovlari."""

from tests.helpers import open_identity
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from database.engine import Database
from database.models import CreditWallet, IdentityView, PremiumProfile, utc_now
from services.errors import BotError
from services.messaging import MessagingService


class CreditTests(unittest.IsolatedAsyncioTestCase):
    """Ism ko'rish kreditlari sinovlari."""
    async def asyncSetUp(self):
        """Har bir sinov uchun vaqtinchalik muhitni tayyorlaydi."""
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}")
        await self.db.initialize()
        self.service = MessagingService(self.db.sessions, frozenset({999}))
        for uid in (1, 2, 3):
            await self.service.register(uid)

    async def asyncTearDown(self):
        """Sinovdan keyin vaqtinchalik resurslarni yopadi."""
        await self.db.close()
        self.temp.cleanup()

    async def test_daily_reset_and_unique_views(self):
        """Kunlik kredit yangilanishi va takroriy ko'rishni tekshiradi."""
        await self.service.credit_limit(999, 5)
        await self.service.premium.gift(999, 1, 7)
        self.assertEqual(await self.service.credits(1), (5, 5))
        await self.service.set_identity_mode(2, True)
        await self.service.set_identity_mode(3, True)
        first = await self.service.send(2, 1, "one")
        second = await self.service.send(3, 1, "two")
        self.assertEqual((await open_identity(self.service, 1, first.id)).name, "Ali")
        self.assertEqual((await open_identity(self.service, 1, first.id)).name, "Ali")
        self.assertEqual(await self.service.credits(1), (4, 5))
        async with self.db.sessions.begin() as session:
            wallet = await session.get(CreditWallet, 1)
            wallet.last_day -= timedelta(days=3)
            view = await session.get(IdentityView, first.id)
            view.viewed_at -= timedelta(days=3)
        self.assertEqual(await self.service.credits(1), (5, 5))
        self.assertEqual((await open_identity(self.service, 1, second.id, name="Vali")).name, "Vali")
        self.assertEqual(await self.service.credits(1), (4, 5))

    async def test_admin_limits_and_unlimited(self):
        """Admin belgilagan va cheksiz kredit limitlarini tekshiradi."""
        with self.assertRaises(BotError):
            await self.service.credit_limit(2, 5)
        with self.assertRaises(BotError):
            await self.service.credit_limit(999, 2)
        await self.service.credit_limit(999, -1)
        await self.service.premium.gift(999, 1, 1)
        self.assertEqual(await self.service.credits(1), (0, -1))
        await self.service.set_identity_mode(2, True)
        item = await self.service.send(2, 1, "name")
        self.assertEqual((await open_identity(self.service, 1, item.id)).name, "Ali")
        await self.service.credit_limit(999, 3)
        async with self.db.sessions.begin() as session:
            wallet = await session.get(CreditWallet, 1)
            wallet.last_day -= timedelta(days=2)
            view = await session.get(IdentityView, item.id)
            view.viewed_at -= timedelta(days=2)
        self.assertEqual(await self.service.credits(1), (3, 3))

    async def test_legacy_consent_and_expired_gap(self):
        """Eski rozilik va Premium muddati uzilgan holatni tekshiradi."""
        old = await self.service.send(2, 1, "old")
        await self.service.premium.gift(999, 1, 1)
        self.assertEqual((await open_identity(self.service, 1, old.id)).status, "private")
        await self.service.set_identity_mode(2, True)
        self.assertTrue(await self.service.identity_mode(2))
        shared = await self.service.send(2, 1, "new")
        self.assertEqual(await self.service.credits(1), (1, 1))
        self.assertEqual((await open_identity(self.service, 1, shared.id)).name, "Ali")
        now = utc_now()
        async with self.db.sessions.begin() as session:
            profile = await session.get(PremiumProfile, 1)
            profile.expires_at = now - timedelta(days=3)
            wallet = await session.get(CreditWallet, 1)
            wallet.last_day = (now - timedelta(days=4)).date()
            view = await session.get(IdentityView, shared.id)
            view.viewed_at = now - timedelta(days=4)
        with self.assertRaises(BotError):
            await open_identity(self.service, 1, shared.id)
        await self.service.premium.gift(999, 1, 1)
        # Reactivation starts with today's allowance without accumulating past days.
        self.assertEqual(await self.service.credits(1), (1, 1))

    async def test_limit_change_and_legacy_balance(self):
        """Limit o'zgarganda eski balans moslashishini tekshiradi."""
        await self.service.premium.gift(999, 1, 7)
        await self.service.set_identity_mode(2, True)
        item = await self.service.send(2, 1, "name")
        await open_identity(self.service, 1, item.id)
        await self.service.credit_limit(999, 5)
        self.assertEqual(await self.service.credits(1), (4, 5))
        async with self.db.sessions.begin() as session:
            wallet = await session.get(CreditWallet, 1)
            wallet.balance = 20
        self.assertEqual(await self.service.credits(1), (4, 5))
        await self.service.credit_limit(999, 1)
        self.assertEqual(await self.service.credits(1), (0, 1))
