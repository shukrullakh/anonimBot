"""Telegram menus, commands and anonymous messaging."""

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from handlers.localization import LocalizationMiddleware
from handlers.states import Compose
from keyboards.inline import (
    AdminAction, LanguageAction, MessageAction, Navigation, admin_keyboard,
    blocks_keyboard, home_keyboard, inbox_keyboard, language_keyboard,
    message_actions, settings_keyboard,
)
from services.errors import BotError
from services.i18n import LANGUAGES, tr
from services.messaging import MessagingService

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
    link = await personal_link(bot, user.link_code)
    await panel(message, card(f"✨ AnonimBot · {tr('welcome', lang)}",
                              f"🔗 {tr('link_title', lang)}\n{link}\n\n{tr('menu', lang)}"),
                home_keyboard(lang), edit)


async def show_link(message: Message, user_id: int, lang: str, messaging: MessagingService, bot: Bot) -> None:
    user = await messaging.register(user_id, lang)
    await message.answer(card(f"🔗 {tr('link_title', lang)}", await personal_link(bot, user.link_code)))


async def show_inbox(message: Message, user_id: int, page: int, lang: str, messaging: MessagingService) -> None:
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


async def deliver(bot: Bot, chat_id: int, item, lang: str, page: int = 0, history: bool = False) -> None:
    title = tr("incoming" if history and item.recipient_id == chat_id else
               "outgoing" if history else "anonymous", lang)
    if history:
        title += f" · {item.created_at:%Y-%m-%d %H:%M} UTC"
    keyboard = message_actions(item, chat_id, page, lang)
    if item.media:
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


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await message.answer(tr("cancel", lang))


@router.callback_query(LanguageAction.filter())
async def set_language(query: CallbackQuery, callback_data: LanguageAction, messaging: MessagingService) -> None:
    if callback_data.language not in LANGUAGES:
        raise BotError("err_state")
    await messaging.set_language(query.from_user.id, callback_data.language)
    lang = callback_data.language
    await query.answer(tr("language_saved", lang))
    await show_settings(query.message, query.from_user.id, lang, messaging, edit=True)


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
    if action == "admin" and not messaging.is_admin(user_id):
        raise BotError("err_admin")
    await query.answer()
    if action in ("home", "link", "inbox", "blocks"):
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


@router.callback_query(MessageAction.filter())
async def message_action(query: CallbackQuery, callback_data: MessageAction, state: FSMContext,
                         messaging: MessagingService, bot: Bot, lang: str) -> None:
    user_id, action = query.from_user.id, callback_data.action
    if action == "unblock":
        await messaging.unblock(user_id, callback_data.id)
        await query.answer(tr("unblocked", lang))
        await show_blocks(query.message, user_id, 0, lang, messaging)
        return
    item = await messaging.get_message(user_id, callback_data.id)
    if action == "view":
        await query.answer()
        await deliver(bot, user_id, item, lang, callback_data.page, history=True)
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


@router.message(Compose.text, F.text | F.photo | F.video)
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
    elif message.text and message.text.startswith("/"):
        await message.answer(tr("unsupported", lang))
        return
    item = await messaging.send(message.from_user.id, data["target"],
                                message.text or message.caption or "", kind, file_id)
    await state.clear()
    try:
        recipient_lang = await messaging.language(item.recipient_id)
        await deliver(bot, item.recipient_id, item, recipient_lang)
    except TelegramAPIError:
        await message.answer(tr("saved", lang))
        return
    await message.answer(tr("sent", lang), reply_markup=message_actions(item, message.from_user.id, lang=lang))


@router.message(Compose.text)
async def unsupported(message: Message, lang: str) -> None:
    await message.answer(tr("unsupported", lang))


@router.message()
async def fallback(message: Message, lang: str) -> None:
    await message.answer(tr("fallback", lang), reply_markup=home_keyboard(lang))
