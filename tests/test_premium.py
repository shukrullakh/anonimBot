"""Modulning avtomatik sinovlari."""

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from database.engine import Database
from database.models import PremiumProfile, utc_now
from services.errors import BotError
from services.messaging import MessagingService


class PremiumTests(unittest.IsolatedAsyncioTestCase):
    """Premium xizmatlari sinovlari."""
    async def asyncSetUp(self):
        """Har bir sinov uchun vaqtinchalik muhitni tayyorlaydi."""
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}")
        await self.db.initialize()
        self.service = MessagingService(self.db.sessions, frozenset({999}))
        self.premium = self.service.premium
        for uid in (1, 2, 3):
            await self.service.register(uid)

    async def asyncTearDown(self):
        """Sinovdan keyin vaqtinchalik resurslarni yopadi."""
        await self.db.close()
        self.temp.cleanup()

    async def activate(self, uid):
        """Sinovda foydalanuvchi Premium muddatini faollashtiradi."""
        await self.premium.request(uid)
        requests, _ = await self.premium.requests(999, 0)
        request = next(r for r in requests if r.user_id == uid)
        await self.premium.review(999, request.id, True)
        return request.id

    async def test_permissions_request_and_expiry(self):
        """Premium so'rovi, ruxsat va muddatni tekshiradi."""
        with self.assertRaises(BotError):
            await self.premium.require(1)
        with self.assertRaises(BotError):
            await self.premium.set_username(1, "hello")
        await self.premium.request(1)
        with self.assertRaises(BotError):
            await self.premium.request(1)
        requests, _ = await self.premium.requests(999, 0)
        with self.assertRaises(BotError):
            await self.premium.review(2, requests[0].id, True)
        with self.assertRaises(BotError):
            await self.premium.requests(2, 0)
        await self.premium.review(999, requests[0].id, True)
        with self.assertRaises(BotError):
            await self.premium.review(999, requests[0].id, True)
        self.assertTrue((await self.premium.status(1)).active)
        await self.premium.require(1)
        async with self.db.sessions.begin() as session:
            profile = await session.get(PremiumProfile, 1)
            profile.expires_at = utc_now() - timedelta(seconds=1)
        with self.assertRaises(BotError):
            await self.premium.require(1)
        with self.assertRaises(BotError):
            await self.premium.set_username(1, "hello")

    async def test_unique_username_and_link(self):
        """Shaxsiy nomning unikalligi va havolasini tekshiradi."""
        await self.activate(1)
        await self.activate(2)
        await self.premium.set_username(1, "@My_Name")
        with self.assertRaises(BotError):
            await self.premium.set_username(2, "MY_NAME")
        with self.assertRaises(BotError):
            await self.premium.set_username(2, "bad")
        self.assertEqual((await self.service.resolve_link("my_name")).telegram_id, 1)
        self.assertEqual((await self.service.resolve_link("u_my_name")).telegram_id, 1)
        user = await self.service.resolve_link("my_name")
        self.assertEqual(await self.premium.link_payload(user), "my_name")
        with self.assertRaises(BotError):
            await self.premium.set_username(2, "u_other")
        await self.premium.set_username(1, "another_name")
        self.assertIsNone(await self.service.resolve_link("u_my_name"))
        with self.assertRaises(BotError):
            await self.premium.set_username(2, "my_name")
        await self.premium.set_username(1, "my_name")
        self.assertEqual((await self.service.resolve_link("u_my_name")).telegram_id, 1)

    async def test_rejection_and_retry(self):
        """Rad etilgan so'rovni qayta yuborishni tekshiradi."""
        await self.premium.request(3)
        requests, _ = await self.premium.requests(999, 0)
        await self.premium.review(999, requests[0].id, False)
        self.assertEqual((await self.premium.status(3)).request_status, "rejected")
        await self.premium.request(3)
        self.assertEqual(len((await self.premium.requests(999, 0))[0]), 1)


    async def test_plans_admin_snapshot_and_renewal(self):
        """Tarif shartlari va Premium uzayishini tekshiradi."""
        plans = await self.premium.plans()
        self.assertEqual([p.days for p in plans], [1, 3, 7, 30])
        self.assertEqual([p.stars_price.amount for p in plans], [10, 30, 70, 300])
        with self.assertRaises(BotError):
            await self.premium.update_plan(1, 3, "price", 1000)
        await self.premium.update_plan(999, 3, "price", 15000)
        plan = await self.premium.plan(3)
        old_revision = plan.revision
        await self.premium.update_plan(999, 3, "days", 4)
        with self.assertRaises(BotError):
            await self.premium.request(1, 3, old_revision)
        plan = await self.premium.plan(3)
        await self.premium.request(1, 3, plan.revision)
        await self.premium.update_plan(999, 3, "days", 9)
        requests, _ = await self.premium.requests(999, 0)
        self.assertEqual((requests[0].order.days, requests[0].order.price_uzs), (4, 15000))
        await self.premium.review(999, requests[0].id, True)
        expiry = (await self.premium.status(1)).expires_at
        self.assertTrue(timedelta(days=3, hours=23) < expiry - utc_now() <= timedelta(days=4))
        await self.premium.request(1, 1)
        requests, _ = await self.premium.requests(999, 0)
        await self.premium.review(999, requests[0].id, True)
        self.assertEqual((await self.premium.status(1)).expires_at, expiry + timedelta(days=1))
        await self.premium.update_plan(999, 3, "toggle")
        self.assertNotIn(3, [p.id for p in await self.premium.plans()])
        with self.assertRaises(BotError):
            await self.premium.request(2, 3)
        with self.assertRaises(BotError):
            await self.premium.update_plan(999, 3, "days", 0)
