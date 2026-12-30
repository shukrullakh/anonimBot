import asyncio
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import select

from database.engine import Database
from database.models import Message, Report
from keyboards.inline import MessageAction, inbox_keyboard, message_actions
from services.errors import BotError
from services.messaging import MessagingService, RATE_LIMIT


class MessagingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        url = f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}"
        self.db = Database(url)
        await self.db.initialize()
        self.service = MessagingService(self.db.sessions)
        self.alice = await self.service.register(101)
        self.bob = await self.service.register(202)
        await self.service.register(303)

    async def asyncTearDown(self):
        await self.db.close()
        self.temp.cleanup()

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
