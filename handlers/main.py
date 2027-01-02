"""Telegram menus, commands and anonymous messaging."""

import logging
from functools import partial
from html import escape
import unicodedata

from aiogram import Bot, F, Router
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, LabeledPrice, Message, PreCheckoutQuery
from sqlalchemy.exc import SQLAlchemyError

from handlers.localization import LocalizationMiddleware
from handlers.states import Compose, PaymentSupport, PlanEdit, PremiumName
from keyboards.inline import (
    AdminAction, AdminUserAction, CreditAction, FeatureAction, LanguageAction, LegacyModeAction,
    MediaPolicyAction, MessageAction, ModeAction, Navigation, PermissionAction, PlanAction,
    PremiumAction, ReviewAction, ModerationAction, admin_general_keyboard, admin_keyboard,
    admin_user_keyboard, admin_users_keyboard, block_detail_keyboard, block_evidence_text,
    blocks_keyboard, credit_keyboard, feature_list_keyboard, feature_mode_keyboard,
    grant_review_keyboard, home_keyboard, language_keyboard, markup, media_access_keyboard,
    message_actions, mode_keyboard, nav_button, navigation_row, plan_keyboard, plans_keyboard,
    premium_keyboard, report_decision_keyboard, report_list_keyboard, report_notice_keyboard,
    review_keyboard, sanction_confirm_keyboard, sanction_limit_keyboard, sent_reply_keyboard,
    settings_keyboard,
)
from services.errors import BotError
from services.i18n import LANGUAGES, normalize, tr
from services.messaging import MessagingService
from services.moderation import DAILY_LIMITS
from services.plan_display import plan_label, stars_amount
from services.stars import PAYLOAD_PREFIX

logger = logging.getLogger(__name__)

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(
    lambda query: query.from_user is not None
    and isinstance(query.message, Message)
    and query.message.chat.type == ChatType.PRIVATE
    and query.message.chat.id == query.from_user.id
)
router.message.outer_middleware(LocalizationMiddleware())
router.callback_query.outer_middleware(LocalizationMiddleware())


def bold(text: str) -> str:
    """Matnni HTML uchun xavfsiz qilib qalin yozuvga o'raydi."""
    return f"<b>{escape(text, quote=False)}</b>"


def card(title: str, body: str = "") -> str:
    # Keep a leading emoji outside the bold heading.
    """Sarlavha va asosiy matndan Telegram xabarini tayyorlaydi."""
    first, separator, rest = title.partition(" ")
    if separator and first and unicodedata.category(first[0]) == "So":
        heading = f"{escape(first, quote=False)} {bold(rest)}"
    else:
        heading = bold(title)
    return f"{heading}\n\n{escape(body, quote=False)}" if body else heading


async def panel(message: Message, text: str, keyboard, edit: bool = False) -> None:
    """Menyuni yangi xabar sifatida yuboradi yoki mavjud xabarni tahrirlaydi."""
    if edit:
        await message.edit_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)
    else:
        await message.answer(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)


async def current_first_name(bot: Bot, sender_id: int) -> str | None:
    """Yuboruvchining hozirgi ismini Telegram orqali oladi."""
    try:
        chat = await bot.get_chat(sender_id, request_timeout=8)
    except TelegramAPIError as exc:
        raise BotError("err_name_unavailable") from exc
    if chat.id != sender_id or chat.type != ChatType.PRIVATE:
        raise BotError("err_name_unavailable")
    return chat.first_name


async def personal_link(bot: Bot, code: str) -> str:
    """Shaxsiy koddan Telegram havolasini tuzadi."""
    me = await bot.me()
    return f"https://t.me/{me.username}?start={code}"


async def home(message: Message, user_id: int, lang: str, messaging: MessagingService, bot: Bot, edit: bool = False) -> None:
    """Foydalanuvchini ro'yxatdan o'tkazib asosiy menyuni ko'rsatadi."""
    await messaging.register(user_id, lang)
    await panel(message, card(f"✨ AnonimBot · {tr('welcome', lang)}", tr("menu", lang)),
                home_keyboard(lang, messaging.is_admin(user_id)), edit)


async def show_link(message: Message, user_id: int, lang: str, messaging: MessagingService, bot: Bot,
                    edit: bool = False) -> None:
    """Shaxsiy havolani chiqaradi yoki menyuda yangilaydi."""
    user = await messaging.register(user_id, lang)
    text = card(f"🔗 {tr('link_title', lang)}", await personal_link(bot, await messaging.premium.link_payload(user)))
    if edit:
        await panel(message, text, markup([[nav_button("back", "home", lang)]]), edit=True)
    else:
        await message.answer(text, parse_mode=ParseMode.HTML)


async def show_blocks(message: Message, user_id: int, page: int, lang: str, messaging: MessagingService,
                      edit: bool = False) -> None:
    """Bloklanganlar ro'yxatini sahifalab ko'rsatadi."""
    rows, more = await messaging.blocks(user_id, page)
    await panel(message, card(tr("blocked_list", lang), str(page + 1) if rows else tr("no_blocks", lang)),
                blocks_keyboard(rows, page, more, lang), edit=edit)


async def show_settings(message: Message, user_id: int, lang: str, messaging: MessagingService, edit: bool = False) -> None:
    """Foydalanuvchi sozlamalari menyusini ochadi."""
    await panel(message, card(tr("settings_title", lang)),
                settings_keyboard(lang, messaging.is_admin(user_id)), edit)


async def show_mode(message: Message, user_id: int, lang: str, messaging: MessagingService,
                    edit: bool = False) -> None:
    """Ism ulashish tanlovini ko'rsatadi."""
    share = await messaging.identity_mode(user_id)
    await panel(message, card(tr("privacy", lang), tr("mode_help", lang)), mode_keyboard(lang, share), edit)


async def show_language(message: Message, lang: str, edit: bool = False) -> None:
    """Til tanlash menyusini ochadi."""
    await panel(message, card(f"🌐 {tr('choose_language', lang)}"), language_keyboard(lang), edit)


async def show_admin(message: Message, user_id: int, lang: str, messaging: MessagingService, edit: bool = False) -> None:
    """Admin huquqini tekshirib boshqaruv panelini ochadi."""
    if not messaging.is_admin(user_id):
        raise BotError("err_admin")
    await panel(message, card(tr("admin_title", lang)), admin_keyboard(lang), edit)


async def show_admin_users(message, admin_id, lang, messaging, action, page=0, edit=False):
    """Foydalanuvchilar statistikasi yoki ro'yxatini ko'rsatadi."""
    total, active, month, premium_count = await messaging.admin.counts(admin_id)
    if action == "admin_users":
        body = f"{tr('total_users', lang)} · {total}\n{tr('active_24h', lang)} · {active}\n{tr('active_30d', lang)} · {month}\n{tr('premium_count', lang)} · {premium_count}"
        keyboard = admin_users_keyboard(lang)
    else:
        premium = action == "premium_users"
        users, more = await messaging.admin.users(admin_id, page, premium)
        body = f"{tr(action, lang)} · {premium_count if premium else active}"
        if not users:
            body += f"\n{tr('no_records', lang)}"
        keyboard = admin_users_keyboard(lang, page, more, premium, users)
    await panel(message, card(tr("admin_users", lang), body), keyboard, edit)


async def show_transactions(message, admin_id, lang, messaging, page=0, edit=False):
    """Premium faollashuvlarini manbasi bilan ko'rsatadi."""
    rows, more = await messaging.admin.transactions(admin_id, page)
    lines = []
    buttons = []
    for i, (code, days, source, when, legacy, telegram_id) in enumerate(rows, page * 5 + 1):
        label = f"{i} · {tr('source_' + source, lang)} · {days} {tr('day_unit', lang)} · {when:%Y-%m-%d %H:%M} UTC"
        lines.append(label + f" · {telegram_id}" + (f" ({tr('legacy_time', lang)})" if legacy else ""))
        buttons.append([InlineKeyboardButton(text=f"{i} · {telegram_id}",
            callback_data=AdminUserAction(action="view", code=code).pack())])
    keyboard = markup(buttons + navigation_row("transactions", page, more) + [[nav_button("back", "admin_users", lang)]])
    await panel(message, card(tr("last_transactions", lang), "\n".join(lines) or tr("no_records", lang)), keyboard, edit)


async def show_feature(message, admin_id, lang, messaging, kind, edit=False):
    """Funksiyaning joriy ruxsati va tanlovlarini ko'rsatadi."""
    modes = await messaging.feature_modes(admin_id)
    if kind not in modes:
        raise BotError("err_feature")
    await panel(message, card(tr("feature_" + kind, lang), tr("feature_help", lang)),
                feature_mode_keyboard(lang, kind, modes[kind]), edit)


async def show_media_access(message: Message, user_id: int, lang: str, messaging: MessagingService,
                            edit: bool = False) -> None:
    """Media yuborish ruxsatlarini ko'rsatadi."""
    policies = await messaging.media_access(user_id)
    await panel(message, card(tr("media_access", lang), tr("media_access_help", lang)),
                media_access_keyboard(policies, lang), edit)


async def show_premium(message: Message, user_id: int, lang: str, messaging: MessagingService,
                       edit: bool = False) -> None:
    """Premium holati, kreditlar va imkoniyatlarni ko'rsatadi."""
    await messaging.register(user_id, lang)
    status = await messaging.premium.status(user_id)
    lines = [tr("premium_active" if status.active else "premium_inactive", lang)]
    if status.active:
        lines.append(f"{tr('premium_until', lang)}: {status.expires_at:%Y-%m-%d %H:%M}")
        balance, limit = await messaging.credits(user_id)
        lines.append(f"{tr('credit_balance', lang)}: {'∞' if limit == -1 else balance}")
        lines.append(f"{tr('current_name', lang)}: {status.username}" if status.username else tr("premium_name", lang))
        if status.request_status == "pending":
            lines.append(tr("premium_pending", lang))
            lines.append(f"{tr('reference', lang)}: {status.request_id}")
    else:
        if status.request_status == "pending":
            lines.append(tr("premium_pending", lang))
            lines.append(f"{tr('reference', lang)}: {status.request_id}")
        else:
            if status.request_status == "rejected":
                lines.append(tr("premium_rejected", lang))
            lines.append(tr("premium_steps", lang))
    lines.extend(["", tr("grant_notice", lang), "", tr("premium_features", lang), f"• {tr('credit_feature', lang)}",
                  f"• {tr('premium_name', lang)}"])
    text = card(tr("premium", lang), "\n".join(lines))
    # The features label is a section heading within the Premium panel.
    label = escape(tr("premium_features", lang), quote=False)
    text = text.replace(f"\n{label}\n", f"\n{bold(tr('premium_features', lang))}\n", 1)
    await panel(message, text, premium_keyboard(lang, status, messaging.admin_username), edit)


async def show_requests(message: Message, user_id: int, page: int, lang: str,
                        messaging: MessagingService, edit: bool = False) -> None:
    """Admin tasdiqlashi kerak bo'lgan Premium so'rovlarini ko'rsatadi."""
    requests, more = await messaging.premium.requests(user_id, page)
    if not requests:
        await panel(message, tr("no_requests", lang), review_keyboard([], lang, 0, False), edit)
        return
    lines = [f"{page * 5 + i + 1}. {tr('grant_title', lang)} · {req.order.days if req.order else 30} {tr('day_unit', lang)}"
             f"\n{req.created_at:%Y-%m-%d %H:%M} UTC · {req.id}"
             for i, req in enumerate(requests)]
    await panel(message, card(tr("requests", lang), "\n".join(lines)),
                review_keyboard(requests, lang, page, more), edit)


async def show_plans(message: Message, user_id: int, lang: str, messaging: MessagingService,
                     admin: bool = False, edit: bool = False, method: str = "both") -> None:
    """Premium tariflari ro'yxatini ochadi."""
    plans = await messaging.premium.plans(user_id if admin else None)
    text = card(tr("plans", lang), tr("no_plans", lang)) if not plans else card(tr("plans", lang))
    await panel(message, text, plans_keyboard(plans, lang, admin, method), edit)


async def show_plan(message: Message, user_id: int, plan_id: int, lang: str,
                    messaging: MessagingService, admin: bool = False, method: str = "both") -> None:
    """Tanlangan tarif tafsilotlari va amallarini ko'rsatadi."""
    if admin and not messaging.is_admin(user_id):
        raise BotError("err_admin")
    plan = await messaging.premium.plan(plan_id)
    if not admin and not plan.enabled:
        raise BotError("err_plan")
    body = (f"⭐ {plan.days} {tr('day_unit', lang)}" if method == "grant"
            else plan_label(plan.days, stars_amount(plan), lang))
    if not admin and method != "grant" and stars_amount(plan) is not None:
        body += f"\n\n{tr('terms_notice', lang)}"
    if not admin and method != "stars":
        body += f"\n\n{tr('grant_contact_notice', lang)}"
    if admin:
        body += f"\n{tr('enabled' if plan.enabled else 'disabled', lang)}"
    await panel(message, card(tr("plans", lang), body),
                plan_keyboard(plan, lang, admin, method, messaging.admin_username), edit=True)


async def deliver(bot: Bot, chat_id: int, item, lang: str, premium: bool = False) -> Message:
    """Anonim matn yoki mediani qabul qiluvchiga yuboradi."""
    title = tr("anonymous", lang)
    keyboard = message_actions(item, chat_id, lang=lang, premium=premium)
    if item.media and item.media.kind == "sticker":
        return await bot.send_sticker(chat_id, item.media.file_id, reply_markup=keyboard)
    elif item.media and item.media.kind == "voice":
        return await bot.send_voice(chat_id, item.media.file_id, caption=bold(title), parse_mode=ParseMode.HTML, reply_markup=keyboard)
    elif item.media:
        raw_caption = f"{title}\n\n{item.body}".strip()
        caption = f"{bold(title)}\n\n{escape(item.body)}".strip()
        # Telegram captions are limited to 1024 UTF-16 code units.
        if len(raw_caption.encode("utf-16-le")) // 2 > 1024:
            caption = escape(item.body)
        send = {"photo": bot.send_photo, "video": bot.send_video,
                "gif": bot.send_animation, "audio": bot.send_audio,
                "gifdoc": bot.send_document, "audiodoc": bot.send_document}[item.media.kind]
        return await send(chat_id, item.media.file_id, caption=caption, parse_mode=ParseMode.HTML, reply_markup=keyboard)
    else:
        return await bot.send_message(chat_id, f"{bold(title)}\n\n{escape(item.body)}",
                                      parse_mode=ParseMode.HTML, reply_markup=keyboard)


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, state: FSMContext,
                messaging: MessagingService, bot: Bot, lang: str) -> None:
    """Start buyrug'i va shaxsiy havola orqali kirishni boshqaradi."""
    await state.clear()
    user = await messaging.register(message.from_user.id, lang)
    await messaging.admin.touch(user.telegram_id)
    if command.args == "premium":
        await show_premium(message, user.telegram_id, lang, messaging)
        return
    if command.args:
        target = await messaging.resolve_link(command.args)
        if target is None:
            raise BotError("err_link")
        if target.telegram_id == user.telegram_id:
            raise BotError("err_self")
        await state.set_state(Compose.text)
        await state.update_data(target=target.telegram_id)
        await message.answer(tr("compose", lang))
        return
    await home(message, user.telegram_id, lang, messaging, bot)
    await show_link(message, user.telegram_id, lang, messaging, bot)


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, messaging: MessagingService) -> None:
    """Stars to'lovi tasdiqlanishidan oldin buyurtmani tekshiradi."""
    lang = normalize(query.from_user.language_code)
    try:
        valid = await messaging.stars.checkout(query.from_user.id, query.invoice_payload,
                                               query.currency, query.total_amount)
    except Exception:
        valid = False
    await query.answer(ok=valid, error_message=None if valid else tr("checkout_failed", lang))


@router.message(F.successful_payment)
async def successful_payment(message: Message, messaging: MessagingService, lang: str) -> None:
    """Muvaffaqiyatli Stars to'lovini qayd etadi."""
    payment = message.successful_payment
    applied = await messaging.stars.complete(message.from_user.id, payment.invoice_payload,
        payment.currency, payment.total_amount, payment.telegram_payment_charge_id)
    if applied:
        await message.answer(tr("payment_ok", lang))


@router.message(Command("terms"))
async def terms(message: Message, lang: str) -> None:
    """Premium xaridi shartlarini ko'rsatadi."""
    await message.answer(card(tr("payment_title", lang), tr("terms", lang)), parse_mode=ParseMode.HTML)


@router.message(Command("paysupport"))
async def payment_support(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    """To'lov bo'yicha yordam yozish holatini boshlaydi."""
    if not messaging.admin_ids:
        await message.answer(tr("support_unavailable", lang))
        return
    await messaging.register(message.from_user.id, lang)
    await state.clear()
    await state.set_state(PaymentSupport.text)
    await message.answer(tr("support_prompt", lang))


@router.message(Command("supportreply"))
async def support_reply(message: Message, command: CommandObject, messaging: MessagingService,
                        bot: Bot, lang: str) -> None:
    """Admin javobini murojaat egasiga yuboradi."""
    if not messaging.is_admin(message.from_user.id):
        raise BotError("err_admin")
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) != 2 or len(parts[1]) > 2000:
        await message.answer(tr("support_reply_usage", lang))
        return
    owner = await messaging.stars.ticket_owner(message.from_user.id, parts[0])
    recipient_lang = await messaging.language(owner)
    await bot.send_message(owner, card(f"{tr('support_reply_title', recipient_lang)} · {parts[0]}", parts[1]),
                           parse_mode=ParseMode.HTML)
    await message.answer(tr("support_reply_sent", lang))


@router.message(PaymentSupport.text, F.text)
async def submit_support(message: Message, state: FSMContext, messaging: MessagingService,
                         bot: Bot, lang: str) -> None:
    """Foydalanuvchining to'lov murojaatini saqlab adminga bildiradi."""
    ticket_id = await messaging.stars.ticket(message.from_user.id, message.text)
    await state.clear()
    for admin_id in messaging.admin_ids:
        try:
            await bot.send_message(admin_id, card(f"Payment support · {ticket_id}",
                f"{message.text}\n\n/supportreply {ticket_id} <reply>"), parse_mode=ParseMode.HTML)
        except TelegramAPIError:
            pass
    await message.answer(f"{tr('support_sent', lang)}: {ticket_id}")


@router.message(PaymentSupport.text)
async def support_invalid(message: Message, lang: str) -> None:
    """Yordam uchun matn yuborishni eslatadi."""
    await message.answer(tr("support_prompt", lang))


@router.message(Command("rank"))
async def rank_command(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    """Yuborilgan va olingan xabarlar bo'yicha o'rinni ko'rsatadi."""
    await state.clear()
    try:
        await messaging.require_feature(message.from_user.id, "rank")
    except BotError as exc:
        if str(exc) != "err_premium":
            raise
        await show_premium(message, message.from_user.id, lang, messaging)
        return
    position, sent, received = await messaging.admin.rank(message.from_user.id)
    body = (f"{tr('rank_position', lang)} · #{position}\n{tr('rank_total', lang)} · {sent + received}"
            f"\n{tr('rank_sent', lang)} · {sent}\n{tr('rank_received', lang)} · {received}"
            if position else tr("rank_none", lang))
    await message.answer(card(tr("rank_title", lang), body), parse_mode=ParseMode.HTML)


@router.message(Command("premium"))
async def premium_command(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    """Premium menyusini ochadi."""
    await state.clear()
    await show_premium(message, message.from_user.id, lang, messaging)


@router.message(Command("link", "mylink"))
async def link(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot, lang: str) -> None:
    """Shaxsiy havolani chiqaradi."""
    await state.clear()
    await show_link(message, message.from_user.id, lang, messaging, bot)


@router.message(Command("blocks"))
async def blocks(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    """Bloklanganlar ro'yxatini ochadi."""
    await state.clear()
    await show_blocks(message, message.from_user.id, 0, lang, messaging)


@router.message(Command("settings"))
async def settings(message: Message, messaging: MessagingService, lang: str) -> None:
    """Sozlamalar menyusini ochadi."""
    await show_settings(message, message.from_user.id, lang, messaging)


@router.message(Command("mode"))
async def mode_command(message: Message, messaging: MessagingService, lang: str) -> None:
    """Premium foydalanuvchiga ism ulashish sozlamasini ochadi."""
    if not (await messaging.premium.status(message.from_user.id)).active:
        await message.answer(tr("mode_premium", lang))
        await show_premium(message, message.from_user.id, lang, messaging)
        return
    await show_mode(message, message.from_user.id, lang, messaging)


@router.message(Command("info"))
async def info_command(message: Message, messaging: MessagingService, bot: Bot, lang: str) -> None:
    """Javob berilgan eski xabar bo'yicha ruxsatli joriy ismni ko'rsatadi."""
    replied = message.reply_to_message
    if not replied or not replied.from_user or replied.from_user.id != bot.id:
        await message.answer(tr("info_usage", lang))
        return
    message_id = await messaging.delivery_message_id(message.from_user.id, replied.message_id)
    if message_id is None and replied.reply_markup:
        # Eski xabarlarda saqlangan Telegram ID xaritasi bo‘lmasligi mumkin.
        for row in replied.reply_markup.inline_keyboard:
            for button in row:
                data = button.callback_data
                if data and data.startswith("m:"):
                    try:
                        action = MessageAction.unpack(data)
                    except (ValueError, TypeError):
                        continue
                    if action.action in ("reply", "more", "actions", "report", "reveal"):
                        message_id = action.id
                        break
            if message_id:
                break
    if not message_id:
        await message.answer(tr("info_missing", lang))
        return
    item = await messaging.get_message(message.from_user.id, message_id)
    if item.recipient_id != message.from_user.id:
        raise BotError("err_message")
    try:
        result = await messaging.open_identity(message.from_user.id, item.id, source="old",
                                               resolve_name=partial(current_first_name, bot))
    except BotError as exc:
        if str(exc) != "err_premium":
            raise
        await message.answer(tr("err_premium", lang))
        await show_premium(message, message.from_user.id, lang, messaging)
        return
    await message.answer(result.name if result.status == "name" else tr("permission_private", lang))


@router.message(Command("help", "guide"))
async def guide_command(message: Message, lang: str) -> None:
    """Botdan foydalanish yo'riqnomasini chiqaradi."""
    await message.answer(card(tr("guide", lang), tr("guide_text", lang) + "\n\n" + tr("info_help", lang)), parse_mode=ParseMode.HTML)


@router.message(Command("language"))
async def language(message: Message, lang: str) -> None:
    """Til tanlash menyusini ochadi."""
    await show_language(message, lang)


@router.message(Command("myid"))
async def my_id(message: Message, lang: str) -> None:
    # Faqat foydalanuvchining o‘z ID raqami va faqat shaxsiy chatda.
    """Foydalanuvchiga o'z Telegram ID sini ko'rsatadi."""
    await message.answer(f"{tr('your_id', lang)}: {message.from_user.id}")


@router.message(Command("admin"))
async def admin(message: Message, messaging: MessagingService, lang: str) -> None:
    """Admin panelini ochadi."""
    await show_admin(message, message.from_user.id, lang, messaging)


@router.message(Command("gift1", "gift7", "gift30"))
async def gift_command(message: Message, command: CommandObject, messaging: MessagingService,
                       bot: Bot, lang: str) -> None:
    """Admin buyrug'i orqali Premium sovg'a qiladi."""
    if not messaging.is_admin(message.from_user.id):
        raise BotError("err_admin")
    raw = (command.args or "").strip()
    if not raw.isascii() or not raw.isdigit() or len(raw) > 19 or not 0 < int(raw) < 2**63:
        await message.answer(tr("gift_usage", lang))
        return
    recipient_id = int(raw)
    days = {"gift1": 1, "gift7": 7, "gift30": 30}[command.command.lower()]
    expires = await messaging.premium.gift(message.from_user.id, recipient_id, days)
    await message.answer(tr("gift_done", lang))
    recipient_lang = await messaging.language(recipient_id)
    try:
        await bot.send_message(recipient_id, f"{tr('gift_received', recipient_lang)} {expires:%Y-%m-%d %H:%M}")
    except TelegramAPIError:
        pass  # Gift is already saved even if Telegram cannot deliver the notification.


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext, lang: str) -> None:
    """Joriy yozish holatini bekor qiladi."""
    await state.clear()
    await message.answer(tr("cancel", lang))


@router.callback_query(PremiumAction.filter())
async def premium_action(query: CallbackQuery, callback_data: PremiumAction, state: FSMContext,
                         messaging: MessagingService, lang: str) -> None:
    """Premium menyusidagi tugmalarni boshqaradi."""
    user_id = query.from_user.id
    if callback_data.action in ("request", "plans", "stars_plans", "grant_plans"):
        await query.answer()
        method = {"stars_plans": "stars", "grant_plans": "grant"}.get(callback_data.action, "both")
        await state.clear()
        await show_plans(query.message, user_id, lang, messaging, edit=True, method=method)
    elif callback_data.action == "name":
        await messaging.premium.require(user_id)
        await state.clear()
        await state.set_state(PremiumName.text)
        await query.answer()
        await query.message.answer(tr("name_prompt", lang))
    else:
        await query.answer()


@router.callback_query(PlanAction.filter())
async def plan_action(query: CallbackQuery, callback_data: PlanAction, state: FSMContext,
                      messaging: MessagingService, lang: str) -> None:
    """Tarif tanlash, to'lash va tahrirlash amallarini bajaradi."""
    user_id, action, plan_id = query.from_user.id, callback_data.action, callback_data.id
    if action in ("manage", "toggle", "days", "price") and not messaging.is_admin(user_id):
        raise BotError("err_admin")
    if action in ("select", "select_stars", "select_grant", "manage"):
        await query.answer()
        method = {"select_stars": "stars", "select_grant": "grant"}.get(action, "both")
        await show_plan(query.message, user_id, plan_id, lang, messaging, admin=action == "manage", method=method)
    elif action == "grant":
        if not messaging.admin_ids:
            raise BotError("err_grant_unavailable")
        request_id = await messaging.premium.request(user_id, plan_id, callback_data.revision, complimentary=True)
        await query.answer(tr("grant_sent", lang))
        await show_premium(query.message, user_id, lang, messaging, edit=True)
        plan = await messaging.premium.plan(plan_id)
        for admin_id in messaging.admin_ids:
            admin_lang = await messaging.language(admin_id)
            try:
                await query.bot.send_message(admin_id,
                    card(f"{tr('grant_title', admin_lang)} · {plan.days} {tr('day_unit', admin_lang)}",
                         f"{tr('reference', admin_lang)}: {request_id}"),
                    reply_markup=grant_review_keyboard(request_id, admin_lang), parse_mode=ParseMode.HTML)
            except TelegramAPIError:
                pass
    elif action == "request":
        purchase = await messaging.stars.create(user_id, plan_id, callback_data.revision)
        await query.answer()
        await query.bot.send_invoice(
            chat_id=user_id, title=tr("payment_title", lang),
            description=plan_label(purchase.days, purchase.stars, lang),
            payload=PAYLOAD_PREFIX + purchase.id, currency="XTR", provider_token="",
            prices=[LabeledPrice(label=tr("payment_title", lang), amount=purchase.stars)],
            start_parameter="premium",
        )
    elif action == "toggle":
        await messaging.premium.update_plan(user_id, plan_id, "toggle")
        await query.answer(tr("plan_updated", lang))
        await show_plan(query.message, user_id, plan_id, lang, messaging, admin=True)
    elif action in ("days", "price"):
        await state.clear()
        await state.set_state(PlanEdit.value)
        await state.update_data(plan_id=plan_id, field=action)
        await query.answer()
        await query.message.answer(tr("days_prompt" if action == "days" else "stars_prompt", lang))
    else:
        await query.answer()


@router.callback_query(ReviewAction.filter())
async def review_action(query: CallbackQuery, callback_data: ReviewAction, messaging: MessagingService,
                        bot: Bot, lang: str) -> None:
    """Premium so'rovini tasdiqlaydi yoki rad etadi."""
    if callback_data.action not in ("approve", "reject"):
        raise BotError("err_admin")
    approve = callback_data.action == "approve"
    recipient = await messaging.premium.review(query.from_user.id, callback_data.id, approve)
    await query.answer(tr("review_done", lang))
    await show_requests(query.message, query.from_user.id, 0, lang, messaging, edit=True)
    try:
        recipient_lang = await messaging.language(recipient)
        await bot.send_message(recipient, tr("approved" if approve else "rejected", recipient_lang))
    except TelegramAPIError:
        pass


@router.callback_query(LanguageAction.filter())
async def set_language(query: CallbackQuery, callback_data: LanguageAction, messaging: MessagingService) -> None:
    """Tanlangan tilni saqlaydi."""
    if callback_data.language not in LANGUAGES:
        raise BotError("err_state")
    await messaging.set_language(query.from_user.id, callback_data.language)
    lang = callback_data.language
    await query.answer(tr("language_saved", lang))
    await show_settings(query.message, query.from_user.id, lang, messaging, edit=True)


@router.callback_query(MediaPolicyAction.filter())
async def media_policy_action(query: CallbackQuery, callback_data: MediaPolicyAction,
                              messaging: MessagingService, lang: str) -> None:
    """Media turi uchun yuborish ruxsatini o'zgartiradi."""
    policies = await messaging.toggle_media_access(query.from_user.id, callback_data.kind)
    await query.answer(tr("updated", lang))
    await query.message.edit_reply_markup(reply_markup=media_access_keyboard(policies, lang))


@router.callback_query(LegacyModeAction.filter())
async def legacy_mode_action(query: CallbackQuery, messaging: MessagingService, lang: str) -> None:
    """Eski tugma orqali umumiy rozilik bermasdan yangi sozlamani ko'rsatadi."""
    await query.answer()
    await show_mode(query.message, query.from_user.id, lang, messaging, edit=True)


@router.callback_query(ModeAction.filter())
async def mode_action(query: CallbackQuery, callback_data: ModeAction,
                      messaging: MessagingService, lang: str) -> None:
    """Ism ulashish tanlovini saqlaydi."""
    await messaging.set_identity_mode(query.from_user.id, callback_data.share)
    await query.answer(tr("mode_saved", lang))
    await show_mode(query.message, query.from_user.id, lang, messaging, edit=True)


@router.callback_query(CreditAction.filter())
async def credit_action(query: CallbackQuery, callback_data: CreditAction, messaging: MessagingService, lang: str) -> None:
    """Admin tanlagan kunlik kredit limitini saqlaydi."""
    limit = await messaging.credit_limit(query.from_user.id, callback_data.value)
    await query.answer(tr("updated", lang))
    await query.message.edit_reply_markup(reply_markup=credit_keyboard(lang, limit))


@router.callback_query(PermissionAction.filter())
async def permission_action(query: CallbackQuery, callback_data: PermissionAction, lang: str) -> None:
    """Eski bir xabarlik so'rov o'rniga umumiy maxfiylik sozlamasini eslatadi."""
    await query.answer(tr("permission_global", lang), show_alert=True)


async def sanction_history_text(messaging, admin_id, user_id, lang):
    """Foydalanuvchining oxirgi jazolarini ko'rsatish uchun matn tuzadi."""
    rows = await messaging.moderation.history(admin_id, user_id)
    if not rows:
        return tr("sanction_empty", lang)
    return "\n".join(f"{r.created_at:%Y-%m-%d %H:%M} UTC · {r.daily_limit}/day · "
                     f"{r.expires_at:%Y-%m-%d %H:%M} UTC" for r in rows)


async def send_report_media(bot, chat_id, item):
    """Shikoyatdagi mediani vakolatli adminga yuboradi."""
    if not item.media:
        return
    kind = item.media.kind
    method = {"photo": bot.send_photo, "video": bot.send_video, "voice": bot.send_voice,
              "sticker": bot.send_sticker, "gif": bot.send_animation, "audio": bot.send_audio,
              "gifdoc": bot.send_document, "audiodoc": bot.send_document}[kind]
    await method(chat_id, item.media.file_id)


async def show_report_list(message, admin_id, lang, messaging, page=0):
    """Kutilayotgan shikoyatlar sahifasini ochadi."""
    reports, more = await messaging.moderation.pending(admin_id, page)
    await panel(message, card(tr("reports", lang), str(len(reports)) if reports else tr("no_records", lang)),
                report_list_keyboard(reports, lang, page, more), edit=True)


def report_back_keyboard(lang):
    """Shikoyatlar ro'yxatiga qaytish tugmasini tuzadi."""
    return markup([[nav_button("back", "reports", lang)]])


@router.callback_query(ModerationAction.filter())
async def moderation_action(query: CallbackQuery, callback_data: ModerationAction,
                            messaging: MessagingService, bot: Bot, lang: str):
    """Shikoyatni ko'rish, rad etish va jazo qo'llashni boshqaradi."""
    admin_id, action, message_id = query.from_user.id, callback_data.action, callback_data.id
    report, item, status = await messaging.moderation.detail(admin_id, message_id)
    if action == "view":
        await query.answer()
        body = (f"{tr('reporter', lang)} · {report.reporter_id}\n{tr('reported_user', lang)} · {item.sender_id}"
                f"\n{report.created_at:%Y-%m-%d %H:%M} UTC\n{tr('report_status', lang)} · {tr('status_' + status, lang)}"
                f"\n\n{item.body or (tr('media_' + item.media.kind, lang) if item.media else '')}")
        await panel(query.message, card(tr("reports", lang), body),
                    report_decision_keyboard(message_id, lang, bool(item.media), status == "pending"), edit=True)
        return
    if action == "media":
        await query.answer()
        await send_report_media(bot, admin_id, item)
        return
    if status != "pending":
        await query.answer(tr("report_closed", lang), show_alert=True)
        return
    if action == "dismiss":
        await messaging.moderation.dismiss(admin_id, message_id)
        await query.answer(tr("sanction_dismissed", lang))
        await show_report_list(query.message, admin_id, lang, messaging)
        return
    if action in ("limits", "confirm"):
        if action == "confirm" and callback_data.limit not in DAILY_LIMITS:
            raise BotError("err_sanction")
        history = await sanction_history_text(messaging, admin_id, item.sender_id, lang)
        body = f"{tr('sanction_duration', lang)}\n{tr('sanction_history', lang)}\n{history}"
        if action == "confirm":
            body += f"\n\n{tr('sanction_limit', lang)} · {callback_data.limit}"
            keyboard = sanction_confirm_keyboard(message_id, callback_data.limit, lang)
        else:
            body += f"\n\n{tr('sanction_limit', lang)}"
            keyboard = sanction_limit_keyboard(message_id, lang)
        await query.answer()
        await panel(query.message, card(tr("take_action", lang), body), keyboard, edit=True)
        return
    if action == "apply":
        user_id, expires = await messaging.moderation.apply(admin_id, message_id, callback_data.limit)
        history = await sanction_history_text(messaging, admin_id, user_id, lang)
        await query.answer(tr("sanction_done", lang), show_alert=True)
        await panel(query.message, card(tr("sanction_done", lang),
            f"{tr('sanction_history', lang)}\n{history}"), report_back_keyboard(lang), edit=True)
        try:
            user_lang = await messaging.language(user_id)
            await bot.send_message(user_id, f"{tr('sanction_notice', user_lang)}\n"
                                   f"{tr('sanction_limit', user_lang)} · {callback_data.limit}\n"
                                   f"{expires:%Y-%m-%d %H:%M} UTC")
        except TelegramAPIError:
            pass
        return
    raise BotError("err_request")


@router.callback_query(FeatureAction.filter())
async def feature_action(query: CallbackQuery, callback_data: FeatureAction, messaging: MessagingService, lang: str):
    """Admin tanlagan funksiya ruxsatini saqlaydi."""
    await messaging.set_feature(query.from_user.id, callback_data.kind, callback_data.mode)
    await query.answer(tr("updated", lang))
    await show_feature(query.message, query.from_user.id, lang, messaging, callback_data.kind, edit=True)


@router.callback_query(AdminUserAction.filter())
async def admin_user_action(query: CallbackQuery, callback_data: AdminUserAction,
                            messaging: MessagingService, bot: Bot, lang: str):
    """Foydalanuvchi tafsilotlari va Premium sovg'alarini boshqaradi."""
    admin_id, code, action = query.from_user.id, callback_data.code, callback_data.action
    user_id, expires, seen = await messaging.admin.user(admin_id, code)
    if action in ("gift1", "gift7", "gift30"):
        days = int(action[4:])
        expires = await messaging.admin.gift(admin_id, code, days)
        await query.answer(tr("gift_done", lang), show_alert=True)
        try:
            user_lang = await messaging.language(user_id)
            await bot.send_message(user_id, f"{tr('gift_received', user_lang)} {expires:%Y-%m-%d %H:%M}")
        except TelegramAPIError:
            pass
        return
    if action != "view":
        raise BotError("err_user")
    await query.answer()
    status = f"{expires:%Y-%m-%d %H:%M} UTC" if expires else "—"
    last_seen = f"{seen:%Y-%m-%d %H:%M}" if seen else "—"
    body = f"{tr('telegram_id', lang)} · {user_id}\n{tr('premium_until', lang)} · {status}\n{tr('last_seen', lang)} · {last_seen}"
    await panel(query.message, card(tr("user_details", lang), body), admin_user_keyboard(lang, code), edit=True)


@router.callback_query(AdminAction.filter())
async def admin_action(query: CallbackQuery, callback_data: AdminAction, messaging: MessagingService, lang: str) -> None:
    """Botning umumiy sozlamalarini yangilaydi."""
    settings = await messaging.update_setting(query.from_user.id, callback_data.action)
    await query.answer(tr("updated", lang))
    await query.message.edit_reply_markup(reply_markup=admin_general_keyboard(lang, settings))


@router.callback_query(Navigation.filter())
async def navigate(query: CallbackQuery, callback_data: Navigation, messaging: MessagingService,
                   bot: Bot, lang: str, state: FSMContext) -> None:
    """Inline menyular o'rtasida o'tishni boshqaradi."""
    user_id = query.from_user.id
    action = callback_data.action
    admin_actions = ("admin", "requests", "admin_plans", "media_access", "credit_setting",
                     "admin_users", "active_users", "premium_users", "transactions", "admin_functions", "admin_general", "reports")
    if (action in admin_actions or action.startswith("feature_")) and not messaging.is_admin(user_id):
        raise BotError("err_admin")
    if action == "inbox":
        await query.answer(tr("history_removed", lang), show_alert=True)
        return
    await query.answer()
    if action in ("home", "link", "blocks", "premium", "plans", "admin_plans"):
        await state.clear()
    if action == "home":
        await home(query.message, user_id, lang, messaging, bot, edit=True)
    elif action == "link":
        await show_link(query.message, user_id, lang, messaging, bot, edit=True)
    elif action in ("admin_users", "active_users", "premium_users"):
        await show_admin_users(query.message, user_id, lang, messaging, action, callback_data.page, edit=True)
    elif action == "reports":
        await show_report_list(query.message, user_id, lang, messaging, callback_data.page)
    elif action == "transactions":
        await show_transactions(query.message, user_id, lang, messaging, callback_data.page, edit=True)
    elif action == "admin_functions":
        modes = await messaging.feature_modes(user_id)
        await panel(query.message, card(tr("admin_functions", lang), tr("feature_help", lang)),
                    feature_list_keyboard(lang, modes, callback_data.page), edit=True)
    elif action.startswith("feature_"):
        await show_feature(query.message, user_id, lang, messaging, action[8:], edit=True)
    elif action == "admin_general":
        settings = await messaging.settings()
        await panel(message := query.message, card(tr("admin_general", lang)), admin_general_keyboard(lang, settings), edit=True)
    elif action == "credit_setting":
        limit = await messaging.credit_limit(user_id)
        await panel(query.message, card(tr("credit_setting", lang), tr("credit_help", lang)),
                    credit_keyboard(lang, limit), edit=True)
    elif action == "blocks":
        await show_blocks(query.message, user_id, callback_data.page, lang, messaging, edit=True)
    elif action == "privacy":
        await show_mode(query.message, user_id, lang, messaging, edit=True)
    elif action == "guide":
        await panel(query.message, card(tr("guide", lang), tr("guide_text", lang) + "\n\n" + tr("info_help", lang)),
                    settings_keyboard(lang, messaging.is_admin(user_id)), edit=True)
    elif action == "settings":
        await show_settings(query.message, user_id, lang, messaging, edit=True)
    elif action == "language":
        await show_language(query.message, lang, edit=True)
    elif action == "admin":
        await show_admin(query.message, user_id, lang, messaging, edit=True)
    elif action == "media_access":
        await show_media_access(query.message, user_id, lang, messaging, edit=True)
    elif action == "premium":
        await show_premium(query.message, user_id, lang, messaging, edit=True)
    elif action == "requests":
        await show_requests(query.message, user_id, callback_data.page, lang, messaging, edit=True)
    elif action in ("plans", "admin_plans"):
        await show_plans(query.message, user_id, lang, messaging, admin=action == "admin_plans", edit=True)


@router.callback_query(MessageAction.filter())
async def message_action(query: CallbackQuery, callback_data: MessageAction, state: FSMContext,
                         messaging: MessagingService, bot: Bot, lang: str) -> None:
    """Xabarga javob, ism ko'rish, bloklash va shikoyat amallarini boshqaradi."""
    user_id, action = query.from_user.id, callback_data.action
    if action == "block_view":
        block = await messaging.get_block(user_id, callback_data.id)
        await query.answer()
        await panel(query.message, card(tr("block_details", lang),
            f"{tr('block_reason', lang)}\n{block_evidence_text(block, lang)}"),
            block_detail_keyboard(block, callback_data.page, lang), edit=True)
        return
    if action == "unblock":
        await messaging.unblock(user_id, callback_data.id)
        await query.answer(tr("unblocked", lang))
        await show_blocks(query.message, user_id, 0, lang, messaging, edit=True)
        return
    if action == "view":
        await query.answer(tr("history_removed", lang), show_alert=True)
        return
    item = await messaging.get_message(user_id, callback_data.id)
    if action in ("more", "actions"):
        if item.recipient_id != user_id:
            raise BotError("err_message")
        premium = (await messaging.premium.status(user_id)).active
        await query.answer()
        await query.message.edit_reply_markup(reply_markup=message_actions(
            item, user_id, page=callback_data.page, lang=lang,
            premium=premium, expanded=action == "more"))
        return
    if action == "reveal":
        await state.clear()
        try:
            result = await messaging.open_identity(user_id, item.id, resolve_name=partial(current_first_name, bot))
        except BotError as exc:
            if str(exc) != "err_premium":
                raise
            await query.answer()
            await show_premium(query.message, user_id, lang, messaging)
            return
        if result.status == "name":
            await query.answer(result.name, show_alert=True)
        else:
            await query.answer(tr("permission_" + result.status, lang), show_alert=True)
    elif action == "reply":
        other = item.sender_id if item.recipient_id == user_id else item.recipient_id
        await messaging.require_feature(user_id, "reply")
        await state.set_state(Compose.text)
        await state.update_data(target=other, is_reply=True)
        await query.answer()
        await query.message.answer(tr("reply_prompt", lang))
    elif action == "block":
        try:
            await messaging.block(user_id, item.id)
        except BotError as exc:
            if str(exc) != "err_premium":
                raise
            await query.answer()
            await show_premium(query.message, user_id, lang, messaging)
            return
        await query.answer(tr("blocked", lang))
    elif action == "report":
        await messaging.report(user_id, item.id)
        await query.answer(tr("reported", lang))
        for admin_id in messaging.admin_ids:
            try:
                admin_lang = await messaging.language(admin_id)
                await bot.send_message(admin_id, tr("report_notice", admin_lang),
                                       reply_markup=report_notice_keyboard(item.id, admin_lang))
            except TelegramAPIError:
                pass
    else:
        await query.answer()


@router.message(PlanEdit.value, F.text)
async def edit_plan_value(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    """Admin kiritgan tarif qiymatini tekshiradi va saqlaydi."""
    if not messaging.is_admin(message.from_user.id):
        await state.clear()
        raise BotError("err_admin")
    data = await state.get_data()
    field = data.get("field")
    if field not in ("days", "price") or "plan_id" not in data:
        await state.clear()
        raise BotError("err_state")
    raw = message.text.strip()
    if raw == "-" and field == "price":
        value = None
    elif raw.isascii() and raw.isdigit() and len(raw) <= 13:
        value = int(raw)
    else:
        raise BotError("err_plan_value")
    await messaging.premium.update_plan(message.from_user.id, data["plan_id"],
                                        "stars" if field == "price" else field, value)
    await state.clear()
    await message.answer(tr("plan_updated", lang))


@router.message(PlanEdit.value)
async def edit_plan_invalid(message: Message, lang: str) -> None:
    """Tarif qiymati noto'g'ri kiritilganini bildiradi."""
    await message.answer(tr("err_plan_value", lang))


@router.message(PremiumName.text, F.text)
async def premium_name(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot, lang: str) -> None:
    """Premium uchun tanlangan shaxsiy nomni saqlaydi."""
    if message.text.startswith("/"):
        await message.answer(tr("name_prompt", lang))
        return
    name = await messaging.premium.set_username(message.from_user.id, message.text)
    await state.clear()
    await message.answer(f"{tr('name_saved', lang)} {name}\n{await personal_link(bot, name)}")


@router.message(PremiumName.text)
async def premium_name_invalid(message: Message, lang: str) -> None:
    """Shaxsiy nom noto'g'ri kiritilganini bildiradi."""
    await message.answer(tr("name_prompt", lang))


@router.message(Compose.text, F.text | F.photo | F.video | F.voice | F.sticker | F.animation | F.audio | F.document)
async def compose(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot, lang: str) -> None:
    """Kelgan matn yoki mediani anonim xabar sifatida tayyorlaydi."""
    data = await state.get_data()
    if "target" not in data:
        await state.clear()
        raise BotError("err_state")
    kind, file_id = None, None
    if message.photo:
        kind, file_id = "photo", message.photo[-1].file_id
    elif message.video:
        kind, file_id = "video", message.video.file_id
    elif message.animation:
        kind, file_id = "gif", message.animation.file_id
    elif message.audio:
        kind, file_id = "audio", message.audio.file_id
    elif message.document:
        document = message.document
        filename = (document.file_name or "").lower()
        mime = (document.mime_type or "").lower()
        if filename.endswith(".mp3") or mime in ("audio/mpeg", "audio/mp3"):
            kind, file_id = "audiodoc", document.file_id
        elif filename.endswith(".gif") or mime == "image/gif":
            kind, file_id = "gifdoc", document.file_id
        else:
            await message.answer(tr("unsupported", lang))
            return
    elif message.voice:
        kind, file_id = "voice", message.voice.file_id
    elif message.sticker:
        kind, file_id = "sticker", message.sticker.file_id
    elif message.text and message.text.startswith("/"):
        await message.answer(tr("unsupported", lang))
        return
    body = message.text or message.caption or ""
    await finish_send(message, message.from_user.id, data["target"], body, kind, file_id,
                      state, messaging, bot, lang, data.get("is_reply", False))


async def finish_send(message: Message, sender_id: int, target: int, body: str,
                      kind: str | None, file_id: str | None,
                      state: FSMContext, messaging: MessagingService, bot: Bot, lang: str,
                      is_reply: bool = False) -> None:
    """Xabarni saqlaydi, yetkazadi va yuboruvchiga tasdiq beradi."""
    item = await messaging.send(sender_id, target, body, kind, file_id,
                                is_reply=is_reply)
    await state.clear()
    try:
        recipient_lang = await messaging.language(item.recipient_id)
        recipient_premium = (await messaging.premium.status(item.recipient_id)).active
        delivered = await deliver(bot, item.recipient_id, item, recipient_lang, premium=recipient_premium)
    except TelegramAPIError:
        await message.answer(tr("saved", lang))
        return
    if isinstance(delivered, Message):
        try:
            await messaging.record_delivery(item.recipient_id, delivered.message_id, item.id)
        except SQLAlchemyError as exc:
            logger.warning("Could not record delivery mapping: %s", type(exc).__name__)
    await message.answer(tr("sent", lang), reply_markup=sent_reply_keyboard(item.id, lang))


@router.message(Compose.text)
async def unsupported(message: Message, lang: str) -> None:
    """Qo'llab-quvvatlanmaydigan xabar turi haqida bildiradi."""
    await message.answer(tr("unsupported", lang))


@router.message()
async def fallback(message: Message, lang: str) -> None:
    """Mos kelmagan xabarda asosiy menyuga qaytishni taklif qiladi."""
    await message.answer(tr("fallback", lang), reply_markup=home_keyboard(lang))
