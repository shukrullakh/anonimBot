"""Inline tugmalar. Callback ichida Telegram ID saqlanmaydi."""

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.models import Block, Message
from services.messaging import PAGE_SIZE


class MessageAction(CallbackData, prefix="m"):
    action: str
    id: str
    page: int = 0


class Navigation(CallbackData, prefix="n"):
    action: str
    page: int = 0


def message_actions(message: Message, user_id: int, page: int = 0) -> InlineKeyboardMarkup:
    def button(label: str, action: str) -> InlineKeyboardButton:
        return InlineKeyboardButton(text=label, callback_data=MessageAction(
            action=action, id=message.id, page=page
        ).pack())

    rows = [[button("↩️ Javob berish", "reply"), button("🚫 Bloklash", "block")]]
    if message.recipient_id == user_id:
        rows.append([button("⚑ Shikoyat", "report")])
    rows.append([InlineKeyboardButton(text="📥 Tarix", callback_data=Navigation(
        action="inbox", page=page
    ).pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def navigation_row(action: str, page: int, has_next: bool) -> list[list[InlineKeyboardButton]]:
    row = []
    if page > 0:
        row.append(InlineKeyboardButton(text="⬅️", callback_data=Navigation(
            action=action, page=page - 1
        ).pack()))
    if has_next:
        row.append(InlineKeyboardButton(text="➡️", callback_data=Navigation(
            action=action, page=page + 1
        ).pack()))
    return [row] if row else []


def inbox_keyboard(messages: list[Message], user_id: int, page: int, has_next: bool) -> InlineKeyboardMarkup:
    rows = []
    for message in messages:
        direction = "📩" if message.recipient_id == user_id else "📤"
        preview = " ".join(message.body.split())[:35]
        rows.append([InlineKeyboardButton(text=f"{direction} {preview}", callback_data=MessageAction(
            action="view", id=message.id, page=page
        ).pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows + navigation_row("inbox", page, has_next))


def blocks_keyboard(blocks: list[Block], page: int, has_next: bool) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"Blokdan chiqarish {page * PAGE_SIZE + i + 1}",
        callback_data=MessageAction(action="unblock", id=block.id, page=page).pack())]
        for i, block in enumerate(blocks)]
    return InlineKeyboardMarkup(inline_keyboard=rows + navigation_row("blocks", page, has_next))
