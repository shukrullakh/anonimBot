"""Modulning avtomatik sinovlari."""

import unittest
from unittest.mock import AsyncMock

from aiogram.enums import ParseMode
from handlers.main import card, panel


class TitleTests(unittest.IsolatedAsyncioTestCase):
    """HTML sarlavhalari sinovlari."""
    def test_home_heading(self):
        """Asosiy menyu sarlavhasini tekshiradi."""
        self.assertEqual(
            card("✨ AnonimBot · Anonim xabarlar uchun shaxsiy sahifangiz",
                 "Quyidagi menyudan foydalaning."),
            "✨ <b>AnonimBot · Anonim xabarlar uchun shaxsiy sahifangiz</b>\n\nQuyidagi menyudan foydalaning.",
        )

    def test_titles_and_body_are_escaped(self):
        """Sarlavha va matndagi HTML belgilarini tekshiradi."""
        self.assertEqual(card("A & B", "<hello>"), "<b>A &amp; B</b>\n\n&lt;hello&gt;")
        self.assertEqual(card("⚙️ Sozlamalar"), "⚙️ <b>Sozlamalar</b>")

    async def test_panel_sends_html_on_edit_and_answer(self):
        """Menyu yuborish va tahrirlashda HTML ishlatilishini tekshiradi."""
        message = AsyncMock()
        await panel(message, card("Title"), None)
        message.answer.assert_awaited_once_with("<b>Title</b>", reply_markup=None, parse_mode=ParseMode.HTML)
        await panel(message, card("Title"), None, edit=True)
        message.edit_text.assert_awaited_once_with("<b>Title</b>", reply_markup=None, parse_mode=ParseMode.HTML)
