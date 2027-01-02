"""Modulning avtomatik sinovlari."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from handlers.main import deliver
from keyboards.inline import message_actions


class SpacingTests(unittest.IsolatedAsyncioTestCase):
    """Xabar oralig'i va tugmalar joylashuvi sinovlari."""
    async def test_text_has_blank_line(self):
        """Matn oldidagi bo'sh qatorni tekshiradi."""
        bot = AsyncMock()
        item = SimpleNamespace(id="a" * 32, recipient_id=123, media=None, body="gggg")
        await deliver(bot, 123, item, "uz")
        self.assertEqual(bot.send_message.await_args.args[1], "<b>📩 Anonim xabar</b>\n\ngggg")

    async def test_media_caption_has_blank_line(self):
        """Media izohidagi bo'sh qatorni tekshiradi."""
        bot = AsyncMock()
        item = SimpleNamespace(id="a" * 32, recipient_id=123, body="gggg",
                               media=SimpleNamespace(kind="photo", file_id="photo"))
        await deliver(bot, 123, item, "uz")
        self.assertEqual(bot.send_photo.await_args.kwargs["caption"], "<b>📩 Anonim xabar</b>\n\ngggg")

    def test_actions_use_full_rows(self):
        """Ixcham tugma qatorlarini tekshiradi."""
        item = SimpleNamespace(id="a" * 32, recipient_id=123)
        keyboard = message_actions(item, 123)
        self.assertEqual([len(row) for row in keyboard.inline_keyboard], [1, 1])
