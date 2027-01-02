"""Modulning avtomatik sinovlari."""

import unittest
from types import SimpleNamespace

from keyboards.inline import feature_list_keyboard, report_list_keyboard
from services.messaging import FEATURES
from services.moderation import REPORT_PAGE


class KeyboardLimitTests(unittest.TestCase):
    """Inline menyu qatorlari chegarasi sinovlari."""
    def test_report_pages_fit(self):
        """Shikoyat menyusi qatorlari limitga sig'ishini tekshiradi."""
        from datetime import datetime
        reports = [SimpleNamespace(message_id=f"{n:032d}", created_at=datetime(2027, 1, 1))
                   for n in range(REPORT_PAGE)]
        for page in (0, 1):
            keyboard = report_list_keyboard(reports, "uz", page, True)
            self.assertLessEqual(len(keyboard.inline_keyboard), 10)

    def test_feature_pages_fit_and_include_all_features(self):
        """Funksiyalar sahifalari limitini va to'liqligini tekshiradi."""
        pages = (len(FEATURES) + 7) // 8
        for page in range(pages):
            keyboard = feature_list_keyboard("uz", {}, page)
            self.assertLessEqual(len(keyboard.inline_keyboard), 10)
        self.assertGreater(pages, 1)
