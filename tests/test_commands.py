"""Modulning avtomatik sinovlari."""

import unittest
from unittest.mock import AsyncMock

from services.commands import configure_commands


class CommandTests(unittest.IsolatedAsyncioTestCase):
    """Telegram buyruqlari menyusi sinovlari."""
    async def test_registers_default_and_localized_commands(self):
        """Buyruqlar standart va uch tilda o'rnatilishini tekshiradi."""
        bot = AsyncMock()
        await configure_commands(bot)
        calls = bot.set_my_commands.await_args_list
        self.assertEqual([c.kwargs["language_code"] for c in calls], ["", "uz", "ru", "en"])
        for call in calls:
            self.assertEqual([c.command for c in call.args[0]], ["start", "mylink", "help"])
