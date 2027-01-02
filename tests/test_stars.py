"""Modulning avtomatik sinovlari."""

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from database.engine import Database
from database.models import StarPurchase, utc_now
from services.errors import BotError
from services.messaging import MessagingService
from services.stars import PAYLOAD_PREFIX


class StarsTests(unittest.IsolatedAsyncioTestCase):
    """Telegram Stars to'lovlari sinovlari."""
    async def asyncSetUp(self):
        """Har bir sinov uchun vaqtinchalik muhitni tayyorlaydi."""
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}")
        await self.db.initialize()
        self.messaging = MessagingService(self.db.sessions, frozenset({99}))
        self.stars = self.messaging.stars
        await self.messaging.register(1)
        await self.messaging.register(2)
        await self.messaging.premium.update_plan(99, 3, "stars", 50)

    async def asyncTearDown(self):
        """Sinovdan keyin vaqtinchalik resurslarni yopadi."""
        await self.db.close()
        self.temp.cleanup()

    async def purchase(self):
        """Sinov uchun Stars xaridini tayyorlaydi."""
        plan = await self.messaging.premium.plan(3)
        return await self.stars.create(1, 3, plan.revision)

    async def test_checkout_and_idempotent_fulfillment(self):
        """Stars to'lovi takroran faollashtirilmasligini tekshiradi."""
        order = await self.purchase()
        payload = PAYLOAD_PREFIX + order.id
        self.assertFalse(await self.stars.checkout(2, payload, "XTR", 50))
        self.assertFalse(await self.stars.checkout(1, payload, "USD", 50))
        self.assertFalse(await self.stars.checkout(1, payload, "XTR", 49))
        self.assertTrue(await self.stars.checkout(1, payload, "XTR", 50))
        self.assertFalse(await self.stars.checkout(1, payload, "XTR", 50))
        self.assertFalse((await self.messaging.premium.status(1)).active)
        with self.assertRaises(BotError):
            await self.stars.complete(2, payload, "XTR", 50, "charge")
        self.assertTrue(await self.stars.complete(1, payload, "XTR", 50, "charge"))
        expiry = (await self.messaging.premium.status(1)).expires_at
        self.assertFalse(await self.stars.complete(1, payload, "XTR", 50, "charge"))
        self.assertEqual((await self.messaging.premium.status(1)).expires_at, expiry)
        with self.assertRaises(BotError):
            await self.stars.complete(1, payload, "XTR", 50, "different")
        second = await self.purchase()
        with self.assertRaises(BotError):
            await self.stars.complete(1, PAYLOAD_PREFIX + second.id, "XTR", 50, "charge")

    async def test_expiry_price_and_snapshot(self):
        """To'lov muddati, narxi va tarif nusxasini tekshiradi."""
        order = await self.purchase()
        async with self.db.sessions.begin() as session:
            row = await session.get(StarPurchase, order.id)
            row.created_at = utc_now() - timedelta(minutes=16)
        self.assertFalse(await self.stars.checkout(1, PAYLOAD_PREFIX + order.id, "XTR", 50))
        plan = await self.messaging.premium.plan(3)
        await self.messaging.premium.update_plan(99, 3, "stars", 80)
        with self.assertRaises(BotError):
            await self.stars.create(1, 3, plan.revision)
        fresh = await self.purchase()
        await self.messaging.premium.update_plan(99, 3, "days", 10)
        self.assertEqual((fresh.days, fresh.stars), (3, 80))
        await self.messaging.premium.update_plan(99, 3, "stars", None)
        plan = await self.messaging.premium.plan(3)
        with self.assertRaises(BotError):
            await self.stars.create(1, 3, plan.revision)

    async def test_support_access(self):
        """To'lov yordamiga kirish huquqini tekshiradi."""
        ticket = await self.stars.ticket(1, "Payment issue")
        with self.assertRaises(BotError):
            await self.stars.ticket_owner(2, ticket)
        self.assertEqual(await self.stars.ticket_owner(99, ticket), 1)
