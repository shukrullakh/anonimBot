"""Modulning avtomatik sinovlari."""

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from database.engine import Database
from database.models import Sanction, utc_now
from services.errors import BotError
from services.messaging import MessagingService


class ModerationTests(unittest.IsolatedAsyncioTestCase):
    """Shikoyatlar va jazo cheklovlari sinovlari."""
    async def asyncSetUp(self):
        """Har bir sinov uchun vaqtinchalik muhitni tayyorlaydi."""
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}")
        await self.db.initialize()
        self.service = MessagingService(self.db.sessions, frozenset({999}))
        for uid in (1, 2, 3):
            await self.service.register(uid)
        self.mod = self.service.moderation

    async def asyncTearDown(self):
        """Sinovdan keyin vaqtinchalik resurslarni yopadi."""
        await self.db.close()
        self.temp.cleanup()

    async def test_review_and_enforcement(self):
        """Admin qarori va jazo cheklovini tekshiradi."""
        item = await self.service.send(1, 2, "reported")
        await self.service.report(2, item.id)
        pending, more = await self.mod.pending(999)
        self.assertEqual((len(pending), more), (1, False))
        with self.assertRaises(BotError):
            await self.mod.detail(3, item.id)
        with self.assertRaises(BotError):
            await self.mod.apply(999, item.id, 2)
        uid, expires = await self.mod.apply(999, item.id, 1)
        self.assertEqual(uid, 1)
        history = await self.mod.history(999, 1)
        self.assertEqual(history[0].expires_at - history[0].created_at, timedelta(days=7))
        self.assertEqual((await self.mod.detail(999, item.id))[2], "actioned")
        with self.assertRaises(BotError):
            await self.mod.dismiss(999, item.id)
        with self.assertRaises(BotError):
            await self.service.send(1, 3, "blocked today")
        async with self.db.sessions.begin() as session:
            sanction = await session.get(Sanction, history[0].id)
            sanction.expires_at = utc_now() - timedelta(seconds=1)
        await self.service.send(1, 3, "allowed after expiry")

    async def test_dismiss_and_zero_limit(self):
        """Shikoyatni rad etish va nol limitni tekshiradi."""
        first = await self.service.send(1, 2, "first")
        second = await self.service.send(1, 3, "second")
        await self.service.report(2, first.id)
        await self.service.report(3, second.id)
        await self.mod.dismiss(999, first.id)
        self.assertEqual((await self.mod.detail(999, first.id))[2], "dismissed")
        await self.mod.apply(999, second.id, 0)
        with self.assertRaises(BotError):
            await self.service.send(1, 2, "no messages")
        self.assertEqual(len(await self.mod.history(999, 1)), 1)
        self.assertEqual((await self.mod.pending(999))[0], [])
