"""Buyruqlar va anonim yozishmalar."""

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from handlers.states import Compose
from keyboards.inline import (
    MessageAction, Navigation, blocks_keyboard, inbox_keyboard, message_actions,
)
from services.errors import BotError
from services.messaging import MessagingService

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(
    lambda query: isinstance(query.message, Message)
    and query.message.chat.type == ChatType.PRIVATE
    and query.message.chat.id == query.from_user.id
)

HELP = (
    "AnonimBot ga xush kelibsiz!\n"
    "/link — shaxsiy anonim havolangiz\n"
    "/inbox — xabarlar tarixi\n"
    "/blocks — bloklanganlar\n"
    "/cancel — yozishni bekor qilish\n"
    "Faqat matnli xabarlar qo‘llab-quvvatlanadi."
)


async def personal_link(bot: Bot, code: str) -> str:
    me = await bot.me()
    return f"https://t.me/{me.username}?start={code}"


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, state: FSMContext,
                messaging: MessagingService, bot: Bot) -> None:
    await state.clear()
    user = await messaging.register(message.from_user.id)
    if command.args:
        target = await messaging.resolve_link(command.args)
        if target is None:
            raise BotError("Havola topilmadi.")
        if target.telegram_id == user.telegram_id:
            raise BotError("O‘zingizga xabar yubora olmaysiz.")
        await state.set_state(Compose.text)
        await state.update_data(target=target.telegram_id)
        await message.answer("Anonim xabaringizni matn ko‘rinishida yozing. /cancel — bekor qilish.")
        return
    link = await personal_link(bot, user.link_code)
    await message.answer(f"{HELP}\n\nShaxsiy havolangiz:\n{link}")


@router.message(Command("link"))
async def link(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot) -> None:
    await state.clear()
    user = await messaging.register(message.from_user.id)
    await message.answer(f"Shaxsiy havolangiz:\n{await personal_link(bot, user.link_code)}")


async def show_inbox(message: Message, user_id: int, page: int, messaging: MessagingService) -> None:
    rows, has_next = await messaging.history(user_id, page)
    if not rows:
        await message.answer("Xabarlar yo‘q.")
        return
    await message.answer(f"Xabarlar tarixi · {page + 1}-sahifa",
                         reply_markup=inbox_keyboard(rows, user_id, page, has_next))


@router.message(Command("inbox"))
async def inbox(message: Message, state: FSMContext, messaging: MessagingService) -> None:
    await state.clear()
    await show_inbox(message, message.from_user.id, 0, messaging)


async def show_blocks(message: Message, user_id: int, page: int, messaging: MessagingService) -> None:
    rows, has_next = await messaging.blocks(user_id, page)
    if not rows:
        await message.answer("Bloklangan foydalanuvchilar yo‘q.")
        return
    await message.answer(f"Bloklanganlar · {page + 1}-sahifa",
                         reply_markup=blocks_keyboard(rows, page, has_next))


@router.message(Command("blocks"))
async def blocks(message: Message, state: FSMContext, messaging: MessagingService) -> None:
    await state.clear()
    await show_blocks(message, message.from_user.id, 0, messaging)


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Bekor qilindi.")


@router.callback_query(Navigation.filter())
async def navigate(query: CallbackQuery, callback_data: Navigation, messaging: MessagingService) -> None:
    await query.answer()
    if callback_data.action == "inbox":
        await show_inbox(query.message, query.from_user.id, callback_data.page, messaging)
    elif callback_data.action == "blocks":
        await show_blocks(query.message, query.from_user.id, callback_data.page, messaging)


@router.callback_query(MessageAction.filter())
async def message_action(query: CallbackQuery, callback_data: MessageAction, state: FSMContext,
                         messaging: MessagingService) -> None:
    user_id = query.from_user.id
    action = callback_data.action
    if action == "unblock":
        await messaging.unblock(user_id, callback_data.id)
        await query.answer("Blok olib tashlandi.")
        await show_blocks(query.message, user_id, 0, messaging)
        return
    item = await messaging.get_message(user_id, callback_data.id)
    if action == "view":
        await query.answer()
        direction = "Kelgan" if item.recipient_id == user_id else "Yuborilgan"
        await query.message.answer(f"{direction} xabar · {item.created_at:%Y-%m-%d %H:%M} UTC\n\n{item.body}",
                                   reply_markup=message_actions(item, user_id, callback_data.page))
    elif action == "reply":
        other = item.sender_id if item.recipient_id == user_id else item.recipient_id
        await state.set_state(Compose.text)
        await state.update_data(target=other)
        await query.answer()
        await query.message.answer("Anonim javobingizni yozing. /cancel — bekor qilish.")
    elif action == "block":
        await messaging.block(user_id, item.id)
        await query.answer("Bloklandi.")
    elif action == "report":
        await messaging.report(user_id, item.id)
        await query.answer("Shikoyat saqlandi.")
    else:
        await query.answer("Amal topilmadi.")


@router.message(Compose.text, F.text, ~F.text.startswith("/"))
async def compose(message: Message, state: FSMContext, messaging: MessagingService, bot: Bot) -> None:
    data = await state.get_data()
    if "target" not in data:
        await state.clear()
        raise BotError("Yozish seansi tugadi. Havolani qayta oching.")
    item = await messaging.send(message.from_user.id, data["target"], message.text)
    await state.clear()
    try:
        await bot.send_message(item.recipient_id, f"📩 Anonim xabar\n\n{item.body}",
                               reply_markup=message_actions(item, item.recipient_id))
    except TelegramAPIError:
        await message.answer("Xabar saqlandi. Bildirishnoma yetkazilmadi, u tarixda mavjud.")
        return
    await message.answer("✅ Anonim xabar yuborildi.",
                         reply_markup=message_actions(item, message.from_user.id))


@router.message(Compose.text, ~F.text)
async def non_text(message: Message) -> None:
    await message.answer("Iltimos, faqat matn yuboring yoki /cancel ni bosing.")


@router.message()
async def fallback(message: Message) -> None:
    await message.answer("Buyruqlarni ko‘rish uchun /start ni bosing.")
