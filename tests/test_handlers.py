"""Modulning avtomatik sinovlari."""

from tests.helpers import open_identity
import importlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from types import SimpleNamespace
from aiogram.enums import ChatType
from aiogram import Bot, Dispatcher
from aiogram.methods import AnswerCallbackQuery, GetMe, GetChat, SendMessage, SendPhoto, SendVideo, SendSticker, SendVoice, SendAudio, SendAnimation, SendDocument, EditMessageText, EditMessageReplyMarkup, SendInvoice, AnswerPreCheckoutQuery
from aiogram.types import Update, User as TelegramUser

from bot import handle_error
from database.engine import Database
import handlers.main as main_handlers
from keyboards.inline import MessageAction, LanguageAction, AdminAction, PremiumAction, ReviewAction, PlanAction, Navigation, MediaPolicyAction, CreditAction, PermissionAction, ModeAction, LegacyModeAction, FeatureAction, AdminUserAction, ModerationAction
from services.messaging import MessagingService
from tests.helpers import stored_messages


class FakeBot(Bot):
    """Telegramga ulanmasdan so'rovlarni tekshiruvchi bot."""
    def __init__(self):
        """Soxta botning boshlang'ich holatini tayyorlaydi."""
        super().__init__("123456:TEST_TOKEN_FOR_LOCAL_CHECK_ONLY")
        self.calls = []
        self.names = {}

    async def __call__(self, method, request_timeout=None):
        """Telegram so'rovini qayd etib sinov javobini qaytaradi."""
        self.calls.append(method)
        if isinstance(method, GetChat):
            return SimpleNamespace(id=method.chat_id, type=ChatType.PRIVATE,
                                   first_name=self.names.get(method.chat_id, "User"))
        if isinstance(method, GetMe):
            return TelegramUser(id=123456, is_bot=True, first_name="Bot", username="test_anonim_bot")
        if isinstance(method, (SendMessage, AnswerCallbackQuery, SendPhoto, SendVideo, SendSticker, SendVoice, SendAudio, SendAnimation, SendDocument, EditMessageText, EditMessageReplyMarkup, SendInvoice, AnswerPreCheckoutQuery)):
            return True
        raise AssertionError(type(method).__name__)


class HandlerTests(unittest.IsolatedAsyncioTestCase):
    """Telegram handlerlari va callback jarayonlari sinovlari."""
    async def asyncSetUp(self):
        """Har bir sinov uchun vaqtinchalik muhitni tayyorlaydi."""
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(f"sqlite+aiosqlite:///{Path(self.temp.name) / 'test.db'}")
        await self.db.initialize()
        self.service = MessagingService(self.db.sessions, frozenset({101}), "test_admin")
        self.bot = FakeBot()
        for uid in (101, 202):
            await self.service.register(uid)
            await self.service.premium.request(uid)
            requests, _ = await self.service.premium.requests(101, 0)
            await self.service.premium.review(101, requests[0].id, True)
        self.dp = Dispatcher()
        self.dp.include_router(importlib.reload(main_handlers).router)
        self.dp.errors.register(handle_error)
        self.n = 0

    async def asyncTearDown(self):
        """Sinovdan keyin vaqtinchalik resurslarni yopadi."""
        await self.bot.session.close()
        await self.db.close()
        self.temp.cleanup()

    async def message(self, uid, text):
        """Sinov uchun Telegram xabarini handlerga uzatadi."""
        self.n += 1
        update = Update.model_validate({
            "update_id": self.n,
            "message": {"message_id": self.n, "date": datetime.now(timezone.utc),
                        "chat": {"id": uid, "type": "private"},
                        "from": {"id": uid, "is_bot": False, "first_name": "User"},
                        "text": text},
        }, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, update, messaging=self.service)

    async def callback(self, uid, data):
        """Sinov uchun inline tugma bosilishini uzatadi."""
        self.n += 1
        update = Update.model_validate({
            "update_id": self.n,
            "callback_query": {"id": str(self.n), "chat_instance": "test", "data": data,
                "from": {"id": uid, "is_bot": False, "first_name": "User"},
                "message": {"message_id": 1, "date": datetime.now(timezone.utc),
                    "chat": {"id": uid, "type": "private"}, "text": "test"}},
        }, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, update, messaging=self.service)

    async def test_mylink_command(self):
        """Mylink buyrug'i shaxsiy havolani chiqarishini tekshiradi."""
        user = await self.service.register(101)
        await self.message(101, "/mylink")
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 101 and user.link_code in c.text
                            for c in self.bot.calls))

    async def test_start_link_send_reply_inbox(self):
        """Havola orqali xabar yuborish va javob jarayonini tekshiradi."""
        await self.message(101, "/start")
        alice = await self.service.register(101)
        self.assertTrue(any(isinstance(c, SendMessage) and alice.link_code in c.text
                            for c in self.bot.calls))
        await self.message(202, f"/start {alice.link_code}")
        await self.message(202, "Salom")
        rows = await stored_messages(self.service, 101)
        self.assertEqual(rows[0].body, "Salom")
        await self.callback(101, MessageAction(action="reply", id=rows[0].id).pack())
        await self.message(101, "Va alaykum")
        await self.message(202, "/inbox")
        rows = await stored_messages(self.service, 202)
        self.assertEqual(len(rows), 2)
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 202
                            and "Va alaykum" in c.text for c in self.bot.calls))
        incoming = next(row for row in rows if row.recipient_id == 202)
        await self.callback(202, MessageAction(action="report", id=incoming.id).pack())
        await self.callback(202, MessageAction(action="block", id=incoming.id).pack())
        blocks, _ = await self.service.blocks(202, 0)
        self.assertEqual(len(blocks), 1)

        await self.callback(101, LanguageAction(language="en").pack())
        self.assertEqual(await self.service.language(101), "en")
        await self.callback(202, AdminAction(action="media").pack())
        self.assertTrue((await self.service.settings()).media_enabled)
        await self.callback(101, AdminAction(action="media").pack())
        self.assertFalse((await self.service.settings()).media_enabled)
        await self.callback(101, AdminAction(action="media").pack())
        await self.callback(101, Navigation(action="media_access").pack())
        await self.callback(202, MediaPolicyAction(kind="photo").pack())
        self.assertEqual((await self.service.media_access(101))["photo"], "all")
        await self.callback(101, MediaPolicyAction(kind="photo").pack())
        self.assertEqual((await self.service.media_access(101))["photo"], "premium")
        await self.callback(101, MediaPolicyAction(kind="photo").pack())
        await self.message(303, f"/start {alice.link_code}")
        await self.media(303, "photo")
        self.assertTrue(any(isinstance(c, SendPhoto) and c.chat_id == 101 for c in self.bot.calls))
        await self.message(303, f"/start {alice.link_code}")
        await self.media(303, "video")
        self.assertTrue(any(isinstance(c, SendVideo) and c.chat_id == 101 for c in self.bot.calls))
        for kind, method in (("sticker", SendSticker), ("voice", SendVoice)):
            await self.message(303, f"/start {alice.link_code}")
            await self.media(303, kind)
            self.assertTrue(any(isinstance(c, method) and c.chat_id == 101 for c in self.bot.calls))

        await self.service.premium.update_plan(101, 3, "stars", 50)
        await self.callback(303, PremiumAction(action="plans").pack())
        plan = await self.service.premium.plan(3)
        await self.callback(303, PlanAction(action="request", id=3, revision=plan.revision).pack())
        invoice = next(c for c in self.bot.calls if isinstance(c, SendInvoice))
        self.assertEqual((invoice.currency, invoice.prices[0].amount), ("XTR", 50))
        await self.payment(303, invoice.payload)
        self.assertTrue((await self.service.premium.status(303)).active)
        await self.callback(303, PremiumAction(action="name").pack())
        await self.message(303, "cool_name")
        self.assertEqual((await self.service.premium.status(303)).username, "cool_name")
        self.assertEqual((await self.service.resolve_link("cool_name")).telegram_id, 303)
        await self.callback(202, PlanAction(action="price", id=7).pack())
        self.assertEqual((await self.service.premium.plan(7)).stars_price.amount, 70)
        await self.callback(101, PlanAction(action="price", id=7).pack())
        await self.message(101, "250")
        self.assertEqual((await self.service.premium.plan(7)).stars_price.amount, 250)
        await self.callback(101, PlanAction(action="days", id=7).pack())
        await self.message(101, "8")
        self.assertEqual((await self.service.premium.plan(7)).days, 8)
        await self.message(404, "/premium")
        await self.callback(404, PremiumAction(action="grant_plans").pack())
        listing = next(c for c in reversed(self.bot.calls) if isinstance(c, EditMessageText))
        self.assertTrue(all("Stars" not in b.text for row in listing.reply_markup.inline_keyboard for b in row))
        await self.callback(404, PlanAction(action="select_grant", id=30).pack())
        detail = next(c for c in reversed(self.bot.calls) if isinstance(c, EditMessageText))
        self.assertIn("Admin orqali so'rov yuborgandan so'ng so'rovingiz tasdiqlanishi uchun admin bilan bog'laning!", detail.text)
        self.assertNotIn("Stars", detail.text)
        self.assertTrue(any(b.url == "https://t.me/test_admin"
                            for row in detail.reply_markup.inline_keyboard for b in row))
        await self.callback(404, PremiumAction(action="stars_plans").pack())
        stars = next(c for c in reversed(self.bot.calls) if isinstance(c, EditMessageText))
        self.assertTrue(any("Stars" in b.text for row in stars.reply_markup.inline_keyboard for b in row))
        plan = await self.service.premium.plan(1)
        await self.callback(404, PlanAction(action="grant", id=1, revision=plan.revision).pack())
        requests, _ = await self.service.premium.requests(101, 0)
        self.assertEqual(requests[0].order.days, 1)
        self.assertIsNone(requests[0].order.price_uzs)
        await self.callback(202, ReviewAction(action="approve", id=requests[0].id).pack())
        self.assertFalse((await self.service.premium.status(404)).active)
        await self.callback(101, ReviewAction(action="approve", id=requests[0].id).pack())
        self.assertTrue((await self.service.premium.status(404)).active)

    async def info_reply(self, uid, telegram_message_id, internal_id=None, bot_id=None):
        """Eski xabarga javob sifatida Info buyrug'ini sinaydi."""
        self.n += 1
        reply = {"message_id": telegram_message_id, "date": datetime.now(timezone.utc),
                 "chat": {"id": uid, "type": "private"}, "text": "old message",
                 "from": {"id": bot_id or self.bot.id, "is_bot": True, "first_name": "Bot"}}
        if internal_id:
            reply["reply_markup"] = {"inline_keyboard": [[{
                "text": "Reply", "callback_data": MessageAction(action="reply", id=internal_id).pack()}]]}
        update = Update.model_validate({"update_id": self.n, "message": {
            "message_id": self.n, "date": datetime.now(timezone.utc), "chat": {"id": uid, "type": "private"},
            "from": {"id": uid, "is_bot": False, "first_name": "User"},
            "text": "/info", "reply_to_message": reply}}, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, update, messaging=self.service)

    async def test_info_reply_mapping_and_legacy_markup(self):
        """Info buyrug'ining yangi va eski xabarlarni topishini tekshiradi."""
        await self.service.register(303)
        await self.service.set_identity_mode(303, True)
        old = await self.service.send(303, 101, "old")
        self.bot.names[303] = "Ali"
        await self.info_reply(101, 700, internal_id=old.id)
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 101 and c.text == "Ali"
                            for c in self.bot.calls))
        await self.service.record_delivery(101, 701, old.id)
        await self.info_reply(101, 701)
        self.assertEqual(await self.service.credits(101), (0, 1))
        await self.info_reply(101, 702, internal_id=old.id, bot_id=987654)
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 101 and "Reply" in c.text
                            for c in self.bot.calls))
        await self.message(101, "/info")

    async def test_block_list_shows_message_and_admin_policy(self):
        """Blok sababi va admin ruxsatini tekshiradi."""
        item = await self.service.send(202, 101, "A specific message")
        await self.callback(101, MessageAction(action="block", id=item.id).pack())
        await self.message(101, "/blocks")
        listing = next(c for c in reversed(self.bot.calls) if isinstance(c, SendMessage)
                       and c.chat_id == 101 and c.reply_markup)
        button = listing.reply_markup.inline_keyboard[0][0]
        self.assertIn("A specific message", button.text)
        action = MessageAction.unpack(button.callback_data)
        await self.callback(101, action.pack())
        detail = next(c for c in reversed(self.bot.calls) if isinstance(c, EditMessageText))
        self.assertIn("A specific message", detail.text)
        await self.callback(101, Navigation(action="feature_block").pack())
        await self.callback(101, FeatureAction(kind="block", mode="off").pack())
        self.assertEqual((await self.service.feature_modes(101))["block"], "off")

    async def test_report_notification_and_admin_review(self):
        """Shikoyat bildirishnomasi va admin ko'rib chiqishini tekshiradi."""
        item = await self.service.send(202, 101, "<hello> & world")
        await self.callback(101, MessageAction(action="report", id=item.id).pack())
        notice = next(c for c in reversed(self.bot.calls) if isinstance(c, SendMessage) and c.chat_id == 101
                      and c.reply_markup and any(b.callback_data and b.callback_data.startswith("mod:view:")
                      for row in c.reply_markup.inline_keyboard for b in row))
        self.assertIsNotNone(notice)
        await self.callback(202, ModerationAction(action="apply", id=item.id, limit=0).pack())
        self.assertEqual((await self.service.moderation.detail(101, item.id))[2], "pending")
        await self.callback(101, ModerationAction(action="view", id=item.id).pack())
        await self.callback(101, ModerationAction(action="limits", id=item.id).pack())
        await self.callback(101, ModerationAction(action="confirm", id=item.id, limit=10).pack())
        await self.callback(101, ModerationAction(action="apply", id=item.id, limit=10).pack())
        self.assertEqual((await self.service.moderation.history(101, 202))[0].daily_limit, 10)

    async def test_dismiss_returns_to_report_list_without_new_message(self):
        """Rad etilganda mavjud menyuga qaytilishini tekshiradi."""
        item = await self.service.send(202, 101, "reported")
        await self.service.report(101, item.id)
        await self.callback(101, ModerationAction(action="view", id=item.id).pack())
        self.assertTrue(any(isinstance(c, EditMessageText) for c in self.bot.calls))
        self.bot.calls.clear()
        await self.callback(101, ModerationAction(action="dismiss", id=item.id).pack())
        self.assertEqual((await self.service.moderation.detail(101, item.id))[2], "dismissed")
        self.assertTrue(any(isinstance(c, EditMessageText) and c.reply_markup
                            for c in self.bot.calls))
        self.assertFalse(any(isinstance(c, SendMessage) for c in self.bot.calls))

    async def test_sent_and_received_buttons_are_different(self):
        """Yuboruvchi va qabul qiluvchi tugmalari farqini tekshiradi."""
        from keyboards.inline import message_actions
        item = await self.service.send(202, 101, "hello")
        received = message_actions(item, 101)
        self.assertEqual([len(row) for row in received.inline_keyboard], [1, 1])
        self.assertIsNone(message_actions(item, 202))
        expanded = message_actions(item, 101, expanded=True)
        self.assertEqual([len(row) for row in expanded.inline_keyboard], [3, 1])
        await self.callback(101, MessageAction(action="more", id=item.id).pack())
        self.assertTrue(any(isinstance(c, EditMessageReplyMarkup) for c in self.bot.calls))
        await self.callback(101, MessageAction(action="actions", id=item.id).pack())
        self.assertTrue(any(isinstance(c, EditMessageReplyMarkup) and c.reply_markup
                            and [len(r) for r in c.reply_markup.inline_keyboard] == [1, 1]
                            for c in self.bot.calls))


    async def test_sent_confirmation_has_only_reply(self):
        """Yuborish tasdig'ida faqat Javob tugmasi borligini tekshiradi."""
        recipient = await self.service.register(101)
        await self.message(202, f"/start {recipient.link_code}")
        await self.message(202, "Hello")
        confirmation = next(c for c in reversed(self.bot.calls)
                            if isinstance(c, SendMessage) and c.chat_id == 202)
        rows = confirmation.reply_markup.inline_keyboard
        self.assertEqual([len(row) for row in rows], [1])
        action = MessageAction.unpack(rows[0][0].callback_data)
        self.assertEqual(action.action, "reply")
        await self.callback(202, action.pack())
        await self.message(202, "Follow-up")
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 101
                            and "Follow-up" in c.text for c in self.bot.calls))

    async def test_reveal_uses_current_telegram_name_each_time(self):
        """Har bosishda Telegramning joriy ismi olinishini tekshiradi."""
        await self.service.set_identity_mode(202, True)
        item = await self.service.send(202, 101, "hello")
        self.bot.names[202] = "New"
        await self.callback(101, MessageAction(action="reveal", id=item.id).pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.text == "New" for c in self.bot.calls))
        self.bot.names[202] = "Newest"
        await self.callback(101, MessageAction(action="reveal", id=item.id).pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.text == "Newest" for c in self.bot.calls))
        self.assertEqual(sum(isinstance(c, GetChat) for c in self.bot.calls), 2)

    async def test_failed_live_lookup_does_not_spend_credit(self):
        """Ism olinmasa kredit sarflanmasligini tekshiradi."""
        await self.service.set_identity_mode(202, True)
        item = await self.service.send(202, 101, "hello")
        self.bot.names[202] = None
        await self.callback(101, MessageAction(action="reveal", id=item.id).pack())
        self.assertEqual(await self.service.credits(101), (1, 1))
        self.bot.names[202] = "Current"
        await self.callback(101, MessageAction(action="reveal", id=item.id).pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.text == "Current" for c in self.bot.calls))
        self.assertEqual(await self.service.credits(101), (0, 1))

    async def test_delivery_title_is_bold_and_text_escaped(self):
        """Xabar sarlavhasi va HTML himoyasini tekshiradi."""
        target = await self.service.register(101)
        await self.message(202, f"/start {target.link_code}")
        await self.message(202, "<b>hello</b> & world")
        delivered = next(c for c in reversed(self.bot.calls) if isinstance(c, SendMessage)
                         and c.chat_id == 101 and "&lt;b&gt;" in c.text)
        self.assertTrue(delivered.text.startswith("<b>"))
        self.assertNotIn("━━━━━━━━━━━━━━", delivered.text)
        self.assertIn("&amp;", delivered.text)

    async def test_audio_gif_and_rank_controls(self):
        """Audio, GIF va reyting sozlamalarini tekshiradi."""
        target = await self.service.register(101)
        for kind, method in (("gif", SendAnimation), ("audio", SendAudio), ("mp3file", SendDocument), ("giffile", SendDocument)):
            await self.message(303, f"/start {target.link_code}")
            await self.media(303, kind)
            self.assertTrue(any(isinstance(c, method) and c.chat_id == 101 for c in self.bot.calls))
        await self.callback(101, FeatureAction(kind="audio", mode="off").pack())
        await self.message(303, f"/start {target.link_code}")
        before = sum(isinstance(c, SendAudio) for c in self.bot.calls)
        await self.media(303, "audio")
        self.assertEqual(sum(isinstance(c, SendAudio) for c in self.bot.calls), before)
        before_docs = sum(isinstance(c, SendDocument) for c in self.bot.calls)
        await self.media(303, "mp3file")
        self.assertEqual(sum(isinstance(c, SendDocument) for c in self.bot.calls), before_docs)
        await self.callback(101, FeatureAction(kind="rank", mode="premium").pack())
        await self.message(303, "/rank")
        await self.callback(101, FeatureAction(kind="rank", mode="off").pack())
        self.assertEqual((await self.service.feature_modes(101))["rank"], "off")

    async def test_rank_and_separate_link(self):
        """Reyting va alohida havola xabarini tekshiradi."""
        await self.message(101, "/start")
        messages = [c for c in self.bot.calls if isinstance(c, SendMessage) and c.chat_id == 101]
        self.assertTrue(messages[-2].reply_markup)
        self.assertIn("https://t.me/", messages[-1].text)
        await self.service.send(202, 101, "hello")
        await self.message(202, "/rank")
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 202 and "#1" in c.text
                            for c in self.bot.calls))
        item = (await stored_messages(self.service, 101))[0]
        from keyboards.inline import message_actions
        keyboard = message_actions(item, 101)
        self.assertFalse(any(b.callback_data and b.callback_data.startswith("n:link:")
                             for row in keyboard.inline_keyboard for b in row))

    async def test_admin_sections_and_access(self):
        """Admin bo'limlari va kirish huquqlarini tekshiradi."""
        await self.message(101, "/start")
        home = next(c for c in reversed(self.bot.calls) if isinstance(c, SendMessage) and c.chat_id == 101 and c.reply_markup)
        self.assertTrue(any(b.callback_data.startswith("n:admin:")
                            for row in home.reply_markup.inline_keyboard for b in row if b.callback_data))
        await self.callback(101, Navigation(action="admin_users").pack())
        await self.callback(101, Navigation(action="premium_users").pack())
        await self.callback(101, Navigation(action="transactions").pack())
        await self.callback(101, Navigation(action="admin_functions").pack())
        await self.callback(101, Navigation(action="feature_photo").pack())
        await self.callback(202, FeatureAction(kind="photo", mode="off").pack())
        self.assertEqual((await self.service.feature_modes(101))["photo"], "all")
        await self.callback(101, FeatureAction(kind="photo", mode="off").pack())
        self.assertEqual((await self.service.feature_modes(101))["photo"], "off")
        user = await self.service.register(303)
        await self.callback(202, AdminUserAction(action="gift1", code=user.link_code).pack())
        self.assertFalse((await self.service.premium.status(303)).active)
        await self.callback(101, AdminUserAction(action="gift1", code=user.link_code).pack())
        self.assertTrue((await self.service.premium.status(303)).active)

    async def test_mode_command_and_privacy(self):
        """Mode buyrug'i va maxfiylik tanlovini tekshiradi."""
        self.assertFalse(await self.service.identity_mode(303))
        await self.message(303, "/mode")
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 303
                            and "/mode" in c.text for c in self.bot.calls))
        await self.message(101, "/mode")
        await self.callback(101, ModeAction(share=True).pack())
        self.assertTrue(await self.service.identity_mode(101))
        await self.callback(101, ModeAction(share=False).pack())
        self.assertFalse(await self.service.identity_mode(101))
        await self.message(303, "/help")
        self.assertTrue(any(isinstance(c, SendMessage) and c.chat_id == 303
                            and "Premium" in c.text for c in self.bot.calls))

    async def test_legacy_mode_button_requires_new_choice(self):
        """Eski tugma barcha xabarlar uchun ismni avtomatik ochmasligini tekshiradi."""
        await self.callback(303, LegacyModeAction(share=True).pack())
        self.assertFalse(await self.service.identity_mode(303))
        await self.callback(303, ModeAction(share=True).pack())
        self.assertTrue(await self.service.identity_mode(303))

    async def test_credit_settings_and_legacy_permission(self):
        """Kredit sozlamalari va eski rozilik amallarini tekshiradi."""
        await self.callback(202, CreditAction(value=5).pack())
        self.assertEqual(await self.service.credit_limit(101), 1)
        await self.callback(101, CreditAction(value=3).pack())
        self.assertEqual(await self.service.credit_limit(101), 3)
        await self.service.register(303)
        old = await self.service.send(303, 101, "Old message")
        await self.callback(101, MessageAction(action="reply", id=old.id).pack())
        await self.callback(101, MessageAction(action="reveal", id=old.id).pack())
        self.assertEqual(await self.service.credits(101), (3, 3))
        self.assertEqual((await open_identity(self.service, 101, old.id)).status, "private")
        await self.callback(303, ModeAction(share=True).pack())
        self.assertTrue(await self.service.identity_mode(303))
        self.assertEqual((await open_identity(self.service, 101, old.id)).name, "Ali")
        await self.callback(101, Navigation(action="inbox").pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.show_alert
                            for c in self.bot.calls))

    async def test_gifts_and_name_consent(self):
        """Premium sovg'alari va ism ulashish ruxsatini tekshiradi."""
        await self.message(202, "/gift7 303")
        self.assertFalse((await self.service.premium.status(303)).active)
        await self.message(101, "/gift7 303")
        self.assertTrue((await self.service.premium.status(303)).active)
        await self.message(101, "/gift1 303")
        await self.message(101, "/gift30 303")
        await self.callback(303, ModeAction(share=True).pack())
        await self.message(303, f"/start {(await self.service.register(101)).link_code}")
        await self.message(303, "Ism bilan")
        rows = await stored_messages(self.service, 101)
        item = rows[0]
        self.assertEqual((await open_identity(self.service, 101, item.id, name="User")).name, "User")
        delivered = next(c for c in reversed(self.bot.calls) if isinstance(c, SendMessage) and c.chat_id == 101
                         and c.reply_markup and any(b.callback_data and b.callback_data.startswith("m:more:")
                         for row in c.reply_markup.inline_keyboard for b in row))
        self.assertIsNotNone(delivered)
        await self.callback(101, MessageAction(action="reveal", id=item.id).pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.text == "User" and c.show_alert
                            for c in self.bot.calls))
        await self.message(303, f"/start {(await self.service.register(101)).link_code}")
        await self.service.set_identity_mode(303, False)
        await self.message(303, "Anonim")
        rows = await stored_messages(self.service, 101)
        await self.callback(101, MessageAction(action="reveal", id=rows[0].id).pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.show_alert
                            and c.text != "User" for c in self.bot.calls))

    async def media(self, uid, kind):
        """Sinov uchun media xabarini handlerga uzatadi."""
        self.n += 1
        payloads = {
            "photo": {"photo": [{"file_id": "photo-file", "file_unique_id": "p", "width": 10, "height": 10}]},
            "video": {"video": {"file_id": "video-file", "file_unique_id": "v", "width": 10, "height": 10, "duration": 1}},
            "mp3file": {"document": {"file_id": "mp3-file", "file_unique_id": "mp3", "file_name": "song.mp3", "mime_type": "audio/mpeg"}},
            "giffile": {"document": {"file_id": "gif-doc", "file_unique_id": "gd", "file_name": "clip.gif", "mime_type": "image/gif"}},
            "gif": {"animation": {"file_id": "gif-file", "file_unique_id": "g", "width": 10, "height": 10, "duration": 1},
                    "document": {"file_id": "gif-file", "file_unique_id": "g", "file_name": "animation.mp4", "mime_type": "video/mp4"}},
            "audio": {"audio": {"file_id": "audio-file", "file_unique_id": "au", "duration": 12, "mime_type": "audio/mpeg"}},
            "voice": {"voice": {"file_id": "voice-file", "file_unique_id": "a", "duration": 2}},
            "sticker": {"sticker": {"file_id": "sticker-file", "file_unique_id": "s",
                "type": "regular", "width": 10, "height": 10, "is_animated": False, "is_video": False}},
        }
        payload = payloads[kind]
        update = Update.model_validate({"update_id": self.n, "message": {
            "message_id": self.n, "date": datetime.now(timezone.utc),
            "chat": {"id": uid, "type": "private"},
            "from": {"id": uid, "is_bot": False, "first_name": "User"},
            **payload}}, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, update, messaging=self.service)

    async def payment(self, uid, payload):
        """Sinov uchun Stars to'lovi yangilanishini uzatadi."""
        self.n += 1
        user = {"id": uid, "is_bot": False, "first_name": "User"}
        checkout = Update.model_validate({"update_id": self.n, "pre_checkout_query": {
            "id": "checkout-test", "from": user, "currency": "XTR",
            "total_amount": 50, "invoice_payload": payload}}, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, checkout, messaging=self.service)
        self.assertTrue(any(isinstance(c, AnswerPreCheckoutQuery) and c.ok for c in self.bot.calls))
        self.n += 1
        paid = Update.model_validate({"update_id": self.n, "message": {
            "message_id": self.n, "date": datetime.now(timezone.utc),
            "chat": {"id": uid, "type": "private"}, "from": user,
            "successful_payment": {"currency": "XTR", "total_amount": 50,
                "invoice_payload": payload, "telegram_payment_charge_id": "charge-test",
                "provider_payment_charge_id": ""}}}, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, paid, messaging=self.service)
