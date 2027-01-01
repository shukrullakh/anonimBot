import importlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.methods import AnswerCallbackQuery, GetMe, SendMessage, SendPhoto, SendVideo, SendSticker, SendVoice, EditMessageText, EditMessageReplyMarkup, SendInvoice, AnswerPreCheckoutQuery
from aiogram.types import Update, User as TelegramUser

from bot import handle_error
from database.engine import Database
import handlers.main as main_handlers
from keyboards.inline import MessageAction, LanguageAction, AdminAction, PremiumAction, ReviewAction, PlanAction, Navigation, MediaPolicyAction, SendChoice
from services.messaging import MessagingService


class FakeBot(Bot):
    def __init__(self):
        super().__init__("123456:TEST_TOKEN_FOR_LOCAL_CHECK_ONLY")
        self.calls = []

    async def __call__(self, method, request_timeout=None):
        self.calls.append(method)
        if isinstance(method, GetMe):
            return TelegramUser(id=123456, is_bot=True, first_name="Bot", username="test_anonim_bot")
        if isinstance(method, (SendMessage, AnswerCallbackQuery, SendPhoto, SendVideo, SendSticker, SendVoice, EditMessageText, EditMessageReplyMarkup, SendInvoice, AnswerPreCheckoutQuery)):
            return True
        raise AssertionError(type(method).__name__)


class HandlerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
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
        await self.bot.session.close()
        await self.db.close()
        self.temp.cleanup()

    async def message(self, uid, text):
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
        self.n += 1
        update = Update.model_validate({
            "update_id": self.n,
            "callback_query": {"id": str(self.n), "chat_instance": "test", "data": data,
                "from": {"id": uid, "is_bot": False, "first_name": "User"},
                "message": {"message_id": 1, "date": datetime.now(timezone.utc),
                    "chat": {"id": uid, "type": "private"}, "text": "test"}},
        }, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, update, messaging=self.service)

    async def test_start_link_send_reply_inbox(self):
        await self.message(101, "/start")
        alice = await self.service.register(101)
        self.assertTrue(any(isinstance(c, SendMessage) and alice.link_code in c.text
                            for c in self.bot.calls))
        await self.message(202, f"/start {alice.link_code}")
        await self.message(202, "Salom")
        await self.confirm(202)
        rows, _ = await self.service.history(101, 0)
        self.assertEqual(rows[0].body, "Salom")
        await self.callback(101, MessageAction(action="reply", id=rows[0].id).pack())
        await self.message(101, "Va alaykum")
        await self.confirm(101)
        await self.message(202, "/inbox")
        rows, _ = await self.service.history(202, 0)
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
        await self.confirm(303)
        self.assertTrue(any(isinstance(c, SendPhoto) and c.chat_id == 101 for c in self.bot.calls))
        await self.message(303, f"/start {alice.link_code}")
        await self.media(303, "video")
        await self.confirm(303)
        self.assertTrue(any(isinstance(c, SendVideo) and c.chat_id == 101 for c in self.bot.calls))
        for kind, method in (("sticker", SendSticker), ("voice", SendVoice)):
            await self.message(303, f"/start {alice.link_code}")
            await self.media(303, kind)
            await self.confirm(303)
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

    async def confirm(self, uid, action="anon"):
        prompt = next(c for c in reversed(self.bot.calls) if isinstance(c, SendMessage)
                      and c.chat_id == uid and c.reply_markup
                      and any(b.callback_data and b.callback_data.startswith("c:")
                              for row in c.reply_markup.inline_keyboard for b in row))
        data = next(b.callback_data for row in prompt.reply_markup.inline_keyboard for b in row
                    if b.callback_data and b.callback_data.startswith("c:"))
        nonce = SendChoice.unpack(data).nonce
        await self.callback(uid, SendChoice(action=action, nonce=nonce).pack())

    async def test_gifts_and_name_consent(self):
        await self.message(202, "/gift7 303")
        self.assertFalse((await self.service.premium.status(303)).active)
        await self.message(101, "/gift7 303")
        self.assertTrue((await self.service.premium.status(303)).active)
        await self.message(101, "/gift1 303")
        await self.message(101, "/gift30 303")
        await self.message(303, f"/start {(await self.service.register(101)).link_code}")
        await self.message(303, "Ism bilan")
        await self.confirm(303, "name")
        rows, _ = await self.service.history(101, 0)
        item = rows[0]
        self.assertEqual(await self.service.reveal_name(101, item.id), "User")
        delivered = next(c for c in reversed(self.bot.calls) if isinstance(c, SendMessage) and c.chat_id == 101
                         and c.reply_markup and any(b.callback_data and b.callback_data.startswith("m:reveal:")
                         for row in c.reply_markup.inline_keyboard for b in row))
        self.assertIsNotNone(delivered)
        await self.callback(101, MessageAction(action="reveal", id=item.id).pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.text == "User" and c.show_alert
                            for c in self.bot.calls))
        await self.message(303, f"/start {(await self.service.register(101)).link_code}")
        await self.message(303, "Anonim")
        await self.confirm(303)
        rows, _ = await self.service.history(101, 0)
        await self.callback(101, MessageAction(action="reveal", id=rows[0].id).pack())
        self.assertTrue(any(isinstance(c, AnswerCallbackQuery) and c.show_alert
                            and c.text != "User" for c in self.bot.calls))

    async def media(self, uid, kind):
        self.n += 1
        payloads = {
            "photo": {"photo": [{"file_id": "photo-file", "file_unique_id": "p", "width": 10, "height": 10}]},
            "video": {"video": {"file_id": "video-file", "file_unique_id": "v", "width": 10, "height": 10, "duration": 1}},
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
