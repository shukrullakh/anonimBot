import asyncio
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import select

from database.engine import Database
from database.models import Message, PremiumProfile, Report, utc_now
from datetime import timedelta
from keyboards.inline import MessageAction, inbox_keyboard, message_actions
from services.errors import BotError
from services.messaging import MessagingService, RATE_LIMIT


class MessagingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        url = f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}"
        self.db = Database(url)
        await self.db.initialize()
        self.service = MessagingService(self.db.sessions, frozenset({999}))
        self.alice = await self.service.register(101)
        self.bob = await self.service.register(202)
        await self.service.register(303)
        for uid in (101, 202):
            await self.service.premium.request(uid)
            requests, _ = await self.service.premium.requests(999, 0)
            await self.service.premium.review(999, requests[0].id, True)

    async def asyncTearDown(self):
        await self.db.close()
        self.temp.cleanup()

    async def test_gifts_and_identity_privacy(self):
        with self.assertRaises(BotError):
            await self.service.premium.gift(101, 303, 7)
        old = await self.service.send(101, 303, "Before", shared_first_name="Ali")
        self.assertIsNone(old.identity)
        expiry = await self.service.premium.gift(999, 303, 7)
        extended = await self.service.premium.gift(999, 303, 1)
        self.assertEqual(extended - expiry, timedelta(days=1))
        with self.assertRaises(BotError):
            await self.service.reveal_name(303, old.id)
        anonymous = await self.service.send(101, 303, "Anonymous")
        shared = await self.service.send(202, 303, "Shared", shared_first_name="  Dilnoza  ")
        with self.assertRaises(BotError):
            await self.service.reveal_name(303, anonymous.id)
        self.assertEqual(await self.service.reveal_name(303, shared.id), "Dilnoza")
        with self.assertRaises(BotError):
            await self.service.reveal_name(202, shared.id)
        async with self.db.sessions.begin() as session:
            profile = await session.get(PremiumProfile, 303)
            profile.expires_at = utc_now() - timedelta(seconds=1)
        with self.assertRaises(BotError):
            await self.service.reveal_name(303, shared.id)
        keyboard = message_actions(shared, 303, premium=True)
        self.assertTrue(any("m:reveal:" in b.callback_data for row in keyboard.inline_keyboard
                            for b in row if b.callback_data))

    async def test_registration_link_and_persistence(self):
        again = await self.service.register(101)
        self.assertEqual(self.alice.link_code, again.link_code)
        self.assertNotEqual(self.alice.link_code, self.bob.link_code)
        self.assertEqual((await self.service.resolve_link(self.alice.link_code)).telegram_id, 101)
        self.assertIsNone(await self.service.resolve_link("missing"))
        item = await self.service.send(101, 202, "Salom")
        await self.db.close()
        self.db = Database(f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}")
        async with self.db.sessions() as session:
            self.assertEqual((await session.get(Message, item.id)).body, "Salom")

    async def test_reply_history_and_access(self):
        item = await self.service.send(101, 202, "Salom")
        await self.service.send(202, 101, "Va alaykum")
        rows, more = await self.service.history(101, 0)
        self.assertEqual(len(rows), 2)
        self.assertFalse(more)
        with self.assertRaises(BotError):
            await self.service.get_message(303, item.id)
        with self.assertRaises(BotError):
            await self.service.block(303, item.id)
        with self.assertRaises(BotError):
            await self.service.report(101, item.id)
        keyboard = message_actions(item, 202)
        for row in keyboard.inline_keyboard:
            for button in row:
                if button.callback_data.startswith("m:"):
                    self.assertEqual(MessageAction.unpack(button.callback_data).id, item.id)
        self.assertEqual(MessageAction.unpack(keyboard.inline_keyboard[0][0].callback_data).id, item.id)
        self.assertTrue(inbox_keyboard(rows, 101, 0, False).inline_keyboard)

    async def test_block_unblock_and_report(self):
        item = await self.service.send(101, 202, "Salom")
        await self.service.report(202, item.id)
        with self.assertRaises(BotError):
            await self.service.report(202, item.id)
        async with self.db.sessions() as session:
            self.assertIsNotNone(await session.get(Report, (item.id, 202)))
        await self.service.block(202, item.id)
        await self.service.block(202, item.id)
        with self.assertRaises(BotError):
            await self.service.send(101, 202, "Yana")
        with self.assertRaises(BotError):
            await self.service.send(202, 101, "Javob")
        blocks, _ = await self.service.blocks(202, 0)
        with self.assertRaises(BotError):
            await self.service.unblock(303, blocks[0].id)
        await self.service.unblock(202, blocks[0].id)
        await self.service.send(101, 202, "Yana")

    async def test_validation_and_rate_limit(self):
        for sender, recipient, body in [(101, 101, "x"), (101, 999, "x"),
                                        (101, 202, " "), (101, 202, "x" * 2001)]:
            with self.assertRaises(BotError):
                await self.service.send(sender, recipient, body)
        await self.service.send(101, 202, "bir")
        with self.assertRaises(BotError):
            await self.service.send(101, 202, "bir")
        results = await asyncio.gather(*(
            self.service.send(101, 202, f"x{i}") for i in range(RATE_LIMIT + 2)
        ), return_exceptions=True)
        self.assertEqual(sum(isinstance(result, Message) for result in results), RATE_LIMIT - 1)
        self.assertTrue(all(isinstance(result, (Message, BotError)) for result in results))

    async def test_pagination(self):
        for i in range(5):
            await self.service.send(101, 202, f"x{i}")
        await self.service.send(303, 202, "yana")
        first, more = await self.service.history(202, 0)
        second, last = await self.service.history(202, 1)
        self.assertEqual((len(first), more, len(second), last), (5, True, 1, False))
        with self.assertRaises(BotError):
            await self.service.history(202, -1)

    async def test_media_history_and_duplicate(self):
        item = await self.service.send(101, 202, "caption", "photo", "telegram-file-1")
        loaded = await self.service.get_message(202, item.id)
        self.assertEqual((loaded.media.kind, loaded.media.file_id), ("photo", "telegram-file-1"))
        with self.assertRaises(BotError):
            await self.service.send(101, 202, "caption", "photo", "telegram-file-1")
        video = await self.service.send(101, 202, "", "video", "telegram-file-2")
        self.assertEqual(video.media.kind, "video")
        await self.service.report(202, video.id)
        rows, _ = await self.service.history(202, 0)
        self.assertEqual({row.media.kind for row in rows}, {"photo", "video"})
        for kind in ("voice", "sticker"):
            item = await self.service.send(101, 202, "", kind, f"{kind}-file")
            loaded = await self.service.get_message(202, item.id)
            self.assertEqual(loaded.media.kind, kind)
            with self.assertRaises(BotError):
                await self.service.send(101, 202, "", kind, f"{kind}-file")

    async def test_language_admin_and_settings(self):
        admin = MessagingService(self.db.sessions, frozenset({101}))
        await admin.set_language(202, "ru")
        self.assertEqual(await admin.language(202), "ru")
        with self.assertRaises(BotError):
            await admin.update_setting(202, "maintenance")
        settings = await admin.update_setting(101, "media")
        self.assertFalse(settings.media_enabled)
        with self.assertRaises(BotError):
            await admin.send(101, 202, "", "photo", "file")
        await admin.send(101, 202, "Text works")
        await admin.update_setting(101, "maintenance")
        with self.assertRaises(BotError):
            await admin.send(101, 202, "Blocked by maintenance")
        await admin.update_setting(101, "maintenance")
        settings = await admin.update_setting(101, "rate")
        self.assertEqual(settings.rate_limit, 10)
        fresh = MessagingService(self.db.sessions)
        self.assertEqual((await fresh.settings()).rate_limit, 10)
        self.assertEqual(await fresh.language(202), "ru")


    async def test_per_media_access(self):
        kinds = ("photo", "video", "voice", "sticker")
        self.assertTrue(all(v == "all" for v in (await self.service.media_access(999)).values()))
        with self.assertRaises(BotError):
            await self.service.toggle_media_access(303, "photo")
        with self.assertRaises(BotError):
            await self.service.media_access(303)
        for kind in kinds:
            await self.service.toggle_media_access(999, kind)
            with self.assertRaises(BotError):
                await self.service.send(303, 202, "", kind, f"free-{kind}")
            await self.service.send(101, 303, "", kind, f"premium-{kind}")
        async with self.db.sessions.begin() as session:
            profile = await session.get(PremiumProfile, 101)
            profile.expires_at = utc_now() - timedelta(seconds=1)
        with self.assertRaises(BotError):
            await self.service.send(101, 202, "", "photo", "expired")
        await self.service.toggle_media_access(999, "photo")
        await self.service.send(303, 202, "", "photo", "now-free")
        with self.assertRaises(BotError):
            await self.service.send(303, 202, "", "video", "still-premium")
        await self.service.update_setting(999, "media")
        with self.assertRaises(BotError):
            await self.service.send(101, 202, "", "photo", "disabled")
