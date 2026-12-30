import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from database.engine import Database
from database.models import PremiumProfile, utc_now
from services.errors import BotError
from services.messaging import MessagingService


class PremiumTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}")
        await self.db.initialize()
        self.service = MessagingService(self.db.sessions, frozenset({999}))
        self.premium = self.service.premium
        for uid in (1, 2, 3):
            await self.service.register(uid)

    async def asyncTearDown(self):
        await self.db.close()
        self.temp.cleanup()

    async def activate(self, uid):
        await self.premium.request(uid)
        requests, _ = await self.premium.requests(999, 0)
        request = next(r for r in requests if r.user_id == uid)
        await self.premium.review(999, request.id, True)
        return request.id

    async def test_permissions_request_and_expiry(self):
        with self.assertRaises(BotError):
            await self.service.history(1, 0)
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
        await self.service.history(1, 0)
        async with self.db.sessions.begin() as session:
            profile = await session.get(PremiumProfile, 1)
            profile.expires_at = utc_now() - timedelta(seconds=1)
        with self.assertRaises(BotError):
            await self.service.history(1, 0)
        with self.assertRaises(BotError):
            await self.premium.set_username(1, "hello")

    async def test_unique_username_and_link(self):
        await self.activate(1)
        await self.activate(2)
        await self.premium.set_username(1, "@My_Name")
        with self.assertRaises(BotError):
            await self.premium.set_username(2, "MY_NAME")
        with self.assertRaises(BotError):
            await self.premium.set_username(2, "bad")
        self.assertEqual((await self.service.resolve_link("u_my_name")).telegram_id, 1)
        await self.premium.set_username(1, "another_name")
        self.assertIsNone(await self.service.resolve_link("u_my_name"))
        with self.assertRaises(BotError):
            await self.premium.set_username(2, "my_name")
        await self.premium.set_username(1, "my_name")
        self.assertEqual((await self.service.resolve_link("u_my_name")).telegram_id, 1)

    async def test_rejection_and_retry(self):
        await self.premium.request(3)
        requests, _ = await self.premium.requests(999, 0)
        await self.premium.review(999, requests[0].id, False)
        self.assertEqual((await self.premium.status(3)).request_status, "rejected")
        await self.premium.request(3)
        self.assertEqual(len((await self.premium.requests(999, 0))[0]), 1)
