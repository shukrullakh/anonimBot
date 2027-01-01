"""Telegram menus, commands and anonymous messaging."""

from secrets import token_hex

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from handlers.localization import LocalizationMiddleware
from handlers.states import Compose, PaymentSupport, PlanEdit, PremiumName
from keyboards.inline import (
    AdminAction, SendChoice, LanguageAction, MediaPolicyAction, MessageAction, Navigation, PlanAction, PremiumAction, ReviewAction, admin_keyboard,
    send_choice_keyboard, blocks_keyboard, home_keyboard, inbox_keyboard, language_keyboard,
    message_actions, settings_keyboard, premium_keyboard, review_keyboard, plans_keyboard, plan_keyboard, grant_review_keyboard, media_access_keyboard,
)
from services.errors import BotError
from services.i18n import LANGUAGES, normalize, tr
from services.messaging import MessagingService
from services.plan_display import plan_label, stars_amount
from services.stars import PAYLOAD_PREFIX

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(
    lambda query: isinstance(query.message, Message)
    and query.message.chat.type == ChatType.PRIVATE
    and query.message.chat.id == query.from_user.id
)
router.message.outer_middleware(LocalizationMiddleware())
router.callback_query.outer_middleware(LocalizationMiddleware())


def card(title: str, body: str = "") -> str:
    return f"{title}\n━━━━━━━━━━━━━━\n{body}" if body else title


async def panel(message: Message, text: str, keyboard, edit: bool = False) -> None:
    if edit:
        await message.edit_text(text, reply_markup=keyboard)
    else:
        await message.answer(text, reply_markup=keyboard)


async def personal_link(bot: Bot, code: str) -> str:
    me = await bot.me()
    return f"https://t.me/{me.username}?start={code}"


async def home(message: Message, user_id: int, lang: str, messaging: MessagingService, bot: Bot, edit: bool = False) -> None:
    user = await messaging.register(user_id, lang)
    link = await personal_link(bot, await messaging.premium.link_payload(user))
    await panel(message, card(f"✨ AnonimBot · {tr('welcome', lang)}",
                              f"🔗 {tr('link_title', lang)}\n{link}\n\n{tr('menu', lang)}"),
                home_keyboard(lang), edit)


async def show_link(message: Message, user_id: int, lang: str, messaging: MessagingService, bot: Bot) -> None:
    user = await messaging.register(user_id, lang)
    await message.answer(card(f"🔗 {tr('link_title', lang)}", await personal_link(bot, await messaging.premium.link_payload(user))))


async def show_inbox(message: Message, user_id: int, page: int, lang: str, messaging: MessagingService) -> None:
    if not (await messaging.premium.status(user_id)).active:
        await show_premium(message, user_id, lang, messaging)
        return
    rows, more = await messaging.history(user_id, page)
    if not rows:
        await message.answer(tr("empty", lang))
        return
    await message.answer(card(tr("history", lang), f"{page + 1} / →" if more else str(page + 1)),
                         reply_markup=inbox_keyboard(rows, user_id, page, more, lang))


async def show_blocks(message: Message, user_id: int, page: int, lang: str, messaging: MessagingService) -> None:
    rows, more = await messaging.blocks(user_id, page)
    if not rows:
        await message.answer(tr("no_blocks", lang))
        return
    await message.answer(card(tr("blocked_list", lang), str(page + 1)),
                         reply_markup=blocks_keyboard(rows, page, more, lang))


async def show_settings(message: Message, user_id: int, lang: str, messaging: MessagingService, edit: bool = False) -> None:
    await panel(message, card(tr("settings_title", lang)),
                settings_keyboard(lang, messaging.is_admin(user_id)), edit)


async def show_language(message: Message, lang: str, edit: bool = False) -> None:
    await panel(message, card(f"🌐 {tr('choose_language', lang)}"), language_keyboard(lang), edit)


async def show_admin(message: Message, user_id: int, lang: str, messaging: MessagingService, edit: bool = False) -> None:
    if not messaging.is_admin(user_id):
        raise BotError("err_admin")
    settings = await messaging.settings()
    await panel(message, card(tr("admin_title", lang)), admin_keyboard(lang, settings), edit)


async def show_media_access(message: Message, user_id: int, lang: str, messaging: MessagingService,
                            edit: bool = False) -> None:
    policies = await messaging.media_access(user_id)
    await panel(message, card(tr("media_access", lang), tr("media_access_help", lang)),
                media_access_keyboard(policies, lang), edit)


async def show_premium(message: Message, user_id: int, lang: str, messaging: MessagingService,
                       edit: bool = False) -> None:
    await messaging.register(user_id, lang)
    status = await messaging.premium.status(user_id)
    lines = [tr("premium_active" if status.active else "premium_inactive", lang)]
    if status.active:
        lines.append(f"{tr('premium_until', lang)}: {status.expires_at:%Y-%m-%d %H:%M}")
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
    lines.extend(["", tr("grant_notice", lang), "", tr("premium_features", lang), f"• {tr('premium_history', lang)}",
                  f"• {tr('premium_name', lang)}"])
    await panel(message, card(tr("premium", lang), "\n".join(lines)), premium_keyboard(lang, status, messaging.admin_username), edit)


async def show_requests(message: Message, user_id: int, page: int, lang: str,
                        messaging: MessagingService, edit: bool = False) -> None:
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
    plans = await messaging.premium.plans(user_id if admin else None)
    text = card(tr("plans", lang), tr("no_plans", lang)) if not plans else card(tr("plans", lang))
    await panel(message, text, plans_keyboard(plans, lang, admin, method), edit)


async def show_plan(message: Message, user_id: int, plan_id: int, lang: str,
                    messaging: MessagingService, admin: bool = False, method: str = "both") -> None:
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


async def deliver(bot: Bot, chat_id: int, item, lang: str, page: int = 0, history: bool = False, premium: bool = False) -> None:
    title = tr("incoming" if history and item.recipient_id == chat_id else
               "outgoing" if history else "anonymous", lang)
    if history:
        title += f" · {item.created_at:%Y-%m-%d %H:%M} UTC"
    keyboard = message_actions(item, chat_id, page, lang, premium)
    if item.media and item.media.kind == "sticker":
        await bot.send_sticker(chat_id, item.media.file_id, reply_markup=keyboard)
    elif item.media and item.media.kind == "voice":
        await bot.send_voice(chat_id, item.media.file_id, caption=title, reply_markup=keyboard)
    elif item.media:
        caption = f"{title}\n\n{item.body}".strip()
        # Telegram captions are limited to 1024 UTF-16 code units.
        if len(caption.encode("utf-16-le")) // 2 > 1024:
            caption = item.body
        send = bot.send_photo if item.media.kind == "photo" else bot.send_video
        await send(chat_id, item.media.file_id, caption=caption, reply_markup=keyboard)
    else:
        await bot.send_message(chat_id, f"{title}\n━━━━━━━━━━━━━━\n{item.body}", reply_markup=keyboard)


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, state: FSMContext,
                messaging: MessagingService, bot: Bot, lang: str) -> None:
    await state.clear()
    user = await messaging.register(message.from_user.id, lang)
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


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, messaging: MessagingService) -> None:
    lang = normalize(query.from_user.language_code)
    try:
        valid = await messaging.stars.checkout(query.from_user.id, query.invoice_payload,
                                               query.currency, query.total_amount)
    except Exception:
        valid = False
    await query.answer(ok=valid, error_message=None if valid else tr("checkout_failed", lang))


@router.message(F.successful_payment)
async def successful_payment(message: Message, messaging: MessagingService, lang: str) -> None:
    payment = message.successful_payment
    applied = await messaging.stars.complete(message.from_user.id, payment.invoice_payload,
        payment.currency, payment.total_amount, payment.telegram_payment_charge_id)
    if applied:
        await message.answer(tr("payment_ok", lang))


@router.message(Command("terms"))
async def terms(message: Message, lang: str) -> None:
    await message.answer(card(tr("payment_title", lang), tr("terms", lang)))


@router.message(Command("paysupport"))
async def payment_support(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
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
    if not messaging.is_admin(message.from_user.id):
        raise BotError("err_admin")
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) != 2 or len(parts[1]) > 2000:
        await message.answer(tr("support_reply_usage", lang))
        return
    owner = await messaging.stars.ticket_owner(message.from_user.id, parts[0])
    recipient_lang = await messaging.language(owner)
    await bot.send_message(owner, f"{tr('support_reply_title', recipient_lang)} · {parts[0]}\n\n{parts[1]}")
    await message.answer(tr("support_reply_sent", lang))


@router.message(PaymentSupport.text, F.text)
async def submit_support(message: Message, state: FSMContext, messaging: MessagingService,
                         bot: Bot, lang: str) -> None:
    ticket_id = await messaging.stars.ticket(message.from_user.id, message.text)
    await state.clear()
    for admin_id in messaging.admin_ids:
        try:
            await bot.send_message(admin_id, f"Payment support · {ticket_id}\n\n{message.text}\n\n"
                                   f"/supportreply {ticket_id} <reply>")
        except TelegramAPIError:
            pass
    await message.answer(f"{tr('support_sent', lang)}: {ticket_id}")


@router.message(PaymentSupport.text)
async def support_invalid(message: Message, lang: str) -> None:
    await message.answer(tr("support_prompt", lang))


@router.message(Command("premium"))
async def premium_command(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    await state.clear()
    await show_premium(message, message.from_user.id, lang, messaging)


@router.message(Command("link"))
async def link(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot, lang: str) -> None:
    await state.clear()
    await show_link(message, message.from_user.id, lang, messaging, bot)


@router.message(Command("inbox"))
async def inbox(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    await state.clear()
    await show_inbox(message, message.from_user.id, 0, lang, messaging)


@router.message(Command("blocks"))
async def blocks(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
    await state.clear()
    await show_blocks(message, message.from_user.id, 0, lang, messaging)


@router.message(Command("settings"))
async def settings(message: Message, messaging: MessagingService, lang: str) -> None:
    await show_settings(message, message.from_user.id, lang, messaging)


@router.message(Command("language"))
async def language(message: Message, lang: str) -> None:
    await show_language(message, lang)


@router.message(Command("myid"))
async def my_id(message: Message, lang: str) -> None:
    # Faqat foydalanuvchining o‘z ID raqami va faqat shaxsiy chatda.
    await message.answer(f"{tr('your_id', lang)}: {message.from_user.id}")


@router.message(Command("admin"))
async def admin(message: Message, messaging: MessagingService, lang: str) -> None:
    await show_admin(message, message.from_user.id, lang, messaging)


@router.message(Command("gift1", "gift7", "gift30"))
async def gift_command(message: Message, command: CommandObject, messaging: MessagingService,
                       bot: Bot, lang: str) -> None:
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
    await state.clear()
    await message.answer(tr("cancel", lang))


@router.callback_query(PremiumAction.filter())
async def premium_action(query: CallbackQuery, callback_data: PremiumAction, state: FSMContext,
                         messaging: MessagingService, lang: str) -> None:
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
                    f"{tr('grant_title', admin_lang)} · {plan.days} {tr('day_unit', admin_lang)}\n"
                    f"{tr('reference', admin_lang)}: {request_id}",
                    reply_markup=grant_review_keyboard(request_id, admin_lang))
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
    if callback_data.language not in LANGUAGES:
        raise BotError("err_state")
    await messaging.set_language(query.from_user.id, callback_data.language)
    lang = callback_data.language
    await query.answer(tr("language_saved", lang))
    await show_settings(query.message, query.from_user.id, lang, messaging, edit=True)


@router.callback_query(MediaPolicyAction.filter())
async def media_policy_action(query: CallbackQuery, callback_data: MediaPolicyAction,
                              messaging: MessagingService, lang: str) -> None:
    policies = await messaging.toggle_media_access(query.from_user.id, callback_data.kind)
    await query.answer(tr("updated", lang))
    await query.message.edit_reply_markup(reply_markup=media_access_keyboard(policies, lang))


@router.callback_query(AdminAction.filter())
async def admin_action(query: CallbackQuery, callback_data: AdminAction, messaging: MessagingService, lang: str) -> None:
    settings = await messaging.update_setting(query.from_user.id, callback_data.action)
    await query.answer(tr("updated", lang))
    await query.message.edit_reply_markup(reply_markup=admin_keyboard(lang, settings))


@router.callback_query(Navigation.filter())
async def navigate(query: CallbackQuery, callback_data: Navigation, messaging: MessagingService,
                   bot: Bot, lang: str, state: FSMContext) -> None:
    user_id = query.from_user.id
    action = callback_data.action
    if action in ("admin", "requests", "admin_plans", "media_access") and not messaging.is_admin(user_id):
        raise BotError("err_admin")
    await query.answer()
    if action in ("home", "link", "inbox", "blocks", "premium", "plans", "admin_plans"):
        await state.clear()
    if action == "home":
        await home(query.message, user_id, lang, messaging, bot, edit=True)
    elif action == "link":
        await show_link(query.message, user_id, lang, messaging, bot)
    elif action == "inbox":
        await show_inbox(query.message, user_id, callback_data.page, lang, messaging)
    elif action == "blocks":
        await show_blocks(query.message, user_id, callback_data.page, lang, messaging)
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
    user_id, action = query.from_user.id, callback_data.action
    if action == "unblock":
        await messaging.unblock(user_id, callback_data.id)
        await query.answer(tr("unblocked", lang))
        await show_blocks(query.message, user_id, 0, lang, messaging)
        return
    if action == "view":
        await messaging.premium.require(user_id)
    item = await messaging.get_message(user_id, callback_data.id)
    if action == "view":
        await query.answer()
        await deliver(bot, user_id, item, lang, callback_data.page, history=True, premium=True)
    elif action == "reveal":
        name = await messaging.reveal_name(user_id, item.id)
        await query.answer(name, show_alert=True)
    elif action == "reply":
        other = item.sender_id if item.recipient_id == user_id else item.recipient_id
        await state.set_state(Compose.text)
        await state.update_data(target=other)
        await query.answer()
        await query.message.answer(tr("reply_prompt", lang))
    elif action == "block":
        await messaging.block(user_id, item.id)
        await query.answer(tr("blocked", lang))
    elif action == "report":
        await messaging.report(user_id, item.id)
        await query.answer(tr("reported", lang))
    else:
        await query.answer()


@router.message(PlanEdit.value, F.text)
async def edit_plan_value(message: Message, state: FSMContext, messaging: MessagingService, lang: str) -> None:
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
    await message.answer(tr("err_plan_value", lang))


@router.message(PremiumName.text, F.text)
async def premium_name(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot, lang: str) -> None:
    if message.text.startswith("/"):
        await message.answer(tr("name_prompt", lang))
        return
    name = await messaging.premium.set_username(message.from_user.id, message.text)
    await state.clear()
    await message.answer(f"{tr('name_saved', lang)} {name}\n{await personal_link(bot, name)}")


@router.message(PremiumName.text)
async def premium_name_invalid(message: Message, lang: str) -> None:
    await message.answer(tr("name_prompt", lang))


@router.message(Compose.text, F.text | F.photo | F.video | F.voice | F.sticker)
async def compose(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot, lang: str) -> None:
    data = await state.get_data()
    if "target" not in data:
        await state.clear()
        raise BotError("err_state")
    kind, file_id = None, None
    if message.photo:
        kind, file_id = "photo", message.photo[-1].file_id
    elif message.video:
        kind, file_id = "video", message.video.file_id
    elif message.voice:
        kind, file_id = "voice", message.voice.file_id
    elif message.sticker:
        kind, file_id = "sticker", message.sticker.file_id
    elif message.text and message.text.startswith("/"):
        await message.answer(tr("unsupported", lang))
        return
    body = message.text or message.caption or ""
    if (await messaging.premium.status(data["target"])).active:
        nonce = token_hex(12)
        await state.set_state(Compose.confirm)
        await state.update_data(body=body, kind=kind, file_id=file_id, nonce=nonce)
        await message.answer(tr("send_choice", lang), reply_markup=send_choice_keyboard(lang, nonce))
        return
    await finish_send(message, message.from_user.id, data["target"], body, kind, file_id,
                      None, state, messaging, bot, lang)


async def finish_send(message: Message, sender_id: int, target: int, body: str,
                      kind: str | None, file_id: str | None, shared_name: str | None,
                      state: FSMContext, messaging: MessagingService, bot: Bot, lang: str) -> None:
    item = await messaging.send(sender_id, target, body, kind, file_id, shared_first_name=shared_name)
    await state.clear()
    try:
        recipient_lang = await messaging.language(item.recipient_id)
        recipient_premium = (await messaging.premium.status(item.recipient_id)).active
        await deliver(bot, item.recipient_id, item, recipient_lang, premium=recipient_premium)
    except TelegramAPIError:
        await message.answer(tr("saved", lang))
        return
    sender_premium = (await messaging.premium.status(sender_id)).active
    await message.answer(tr("sent", lang), reply_markup=message_actions(item, sender_id, lang=lang, premium=sender_premium))


@router.callback_query(SendChoice.filter())
async def confirm_send(query: CallbackQuery, callback_data: SendChoice, state: FSMContext,
                       messaging: MessagingService, bot: Bot, lang: str) -> None:
    data = await state.get_data()
    if (await state.get_state() != Compose.confirm.state or data.get("nonce") != callback_data.nonce
            or callback_data.action not in ("anon", "name", "cancel")):
        raise BotError("err_state")
    if callback_data.action == "cancel":
        await state.clear()
        await query.answer(tr("cancel_send", lang))
        return
    await query.answer()
    await finish_send(query.message, query.from_user.id, data["target"], data["body"],
                      data.get("kind"), data.get("file_id"),
                      query.from_user.first_name if callback_data.action == "name" else None,
                      state, messaging, bot, lang)


@router.message(Compose.text)
async def unsupported(message: Message, lang: str) -> None:
    await message.answer(tr("unsupported", lang))


@router.message()
async def fallback(message: Message, lang: str) -> None:
    await message.answer(tr("fallback", lang), reply_markup=home_keyboard(lang))
