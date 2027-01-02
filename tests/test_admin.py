"""Modulning avtomatik sinovlari."""

from tests.helpers import open_identity
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from database.engine import Database
from database.models import Message, UserActivity, utc_now
from services.errors import BotError
from services.messaging import MessagingService


class AdminTests(unittest.IsolatedAsyncioTestCase):
    """Admin boshqaruvi sinovlari."""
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

    async def test_users_and_transactions(self):
        """Admin statistikasi va Premium amallari ro'yxatini tekshiradi."""
        await self.service.admin.touch(1)
        self.assertEqual(await self.service.admin.counts(999), (3, 1, 1, 0))
        await self.service.premium.gift(999, 2, 7)
        await self.service.premium.request(3)
        requests, _ = await self.service.premium.requests(999, 0)
        await self.service.premium.review(999, requests[0].id, True)
        self.assertEqual(await self.service.admin.counts(999), (3, 1, 1, 2))
        rows, more = await self.service.admin.transactions(999)
        self.assertFalse(more)
        self.assertEqual({row[2] for row in rows}, {"gift", "admin"})
        self.assertTrue(all(not row[4] for row in rows))
        users, _ = await self.service.admin.users(999, premium=True)
        self.assertEqual(len(users), 2)
        with self.assertRaises(BotError):
            await self.service.admin.counts(1)
        with self.assertRaises(BotError):
            await self.service.admin.transactions(1)

    async def test_feature_enforcement(self):
        """Funksiya ruxsatlari amalda tekshirilishini sinaydi."""
        with self.assertRaises(BotError):
            await self.service.set_feature(1, "text", "off")
        await self.service.set_feature(999, "text", "off")
        with self.assertRaises(BotError):
            await self.service.send(1, 2, "blocked")
        await self.service.set_feature(999, "text", "premium")
        with self.assertRaises(BotError):
            await self.service.send(1, 2, "blocked")
        await self.service.premium.gift(999, 1, 1)
        await self.service.send(1, 2, "allowed")
        await self.service.set_feature(999, "reply", "off")
        with self.assertRaises(BotError):
            await self.service.send(1, 2, "reply", is_reply=True)
        await self.service.set_feature(999, "text", "all")
        await self.service.send(2, 1, "allowed for all")
        await self.service.set_identity_mode(2, True)
        item = await self.service.send(2, 3, "shared")
        with self.assertRaises(BotError):
            await self.service.set_feature(999, "name_new", "all")
        with self.assertRaises(BotError):
            await open_identity(self.service, 3, item.id)
        await self.service.premium.gift(999, 3, 1)
        self.assertEqual((await open_identity(self.service, 3, item.id)).name, "Ali")
        await self.service.set_feature(999, "name_new", "off")
        with self.assertRaises(BotError):
            await open_identity(self.service, 3, item.id)

    async def test_language_default_and_new_features(self):
        """Standart til va yangi funksiya sozlamalarini tekshiradi."""
        await self.service.register(4, "ru")
        self.assertEqual(await self.service.language(4, "en"), "uz")
        await self.service.set_language(4, "ru")
        self.assertEqual(await self.service.language(4), "ru")
        await self.service.set_feature(999, "gif", "premium")
        with self.assertRaises(BotError):
            await self.service.send(1, 2, "", "gif", "gif-id")
        await self.service.premium.gift(999, 1, 1)
        await self.service.send(1, 2, "", "gif", "gif-id")
        await self.service.set_feature(999, "audio", "off")
        with self.assertRaises(BotError):
            await self.service.send(1, 2, "", "audio", "audio-id")
        await self.service.set_feature(999, "rank", "premium")
        with self.assertRaises(BotError):
            await self.service.require_feature(2, "rank")
        await self.service.require_feature(1, "rank")

    async def test_block_policy_and_evidence(self):
        """Bloklash ruxsati va sabab xabarini tekshiradi."""
        item = await self.service.send(2, 1, "Reason text")
        with self.assertRaises(BotError):
            await self.service.block(1, item.id)
        await self.service.premium.gift(999, 1, 1)
        await self.service.block(1, item.id)
        blocks, _ = await self.service.blocks(1, 0)
        self.assertEqual(blocks[0].evidence.message.body, "Reason text")
        with self.assertRaises(BotError):
            await self.service.get_block(2, blocks[0].id)
        with self.assertRaises(BotError):
            await self.service.set_feature(999, "block", "all")
        await self.service.set_feature(999, "block", "off")
        with self.assertRaises(BotError):
            await self.service.block(1, item.id)
        await self.service.unblock(1, blocks[0].id)
        self.assertEqual((await self.service.blocks(1, 0))[0], [])

    async def test_rank_activity_and_name_policies(self):
        """Faollik, reyting va ism ko'rish siyosatini tekshiradi."""
        await self.service.admin.touch(1)
        await self.service.admin.touch(2)
        async with self.db.sessions.begin() as session:
            activity = await session.get(UserActivity, 2)
            activity.last_seen = utc_now() - timedelta(days=10)
        self.assertEqual(await self.service.admin.counts(999), (3, 1, 2, 0))
        first = await self.service.send(1, 3, "one")
        await self.service.send(1, 3, "two")
        await self.service.send(2, 3, "three")
        self.assertEqual(await self.service.admin.rank(1), (2, 2, 0))
        self.assertEqual(await self.service.admin.rank(2), (3, 1, 0))
        self.assertEqual(await self.service.admin.rank(3), (1, 0, 3))
        await self.service.set_identity_mode(1, True)
        old = await self.service.send(1, 3, "old name")
        new = await self.service.send(1, 3, "new name")
        async with self.db.sessions.begin() as session:
            row = await session.get(Message, old.id)
            row.created_at = utc_now() - timedelta(days=1)
        await self.service.credit_limit(999, 3)
        await self.service.premium.gift(999, 3, 1)
        await self.service.set_feature(999, "name_old", "off")
        with self.assertRaises(BotError):
            await open_identity(self.service, 3, old.id)
        self.assertEqual((await open_identity(self.service, 3, new.id)).name, "Ali")
        await self.service.set_feature(999, "name_new", "off")
        await self.service.set_feature(999, "name_old", "premium")
        self.assertEqual((await open_identity(self.service, 3, old.id)).name, "Ali")
        with self.assertRaises(BotError):
            await open_identity(self.service, 3, new.id, source="old")
