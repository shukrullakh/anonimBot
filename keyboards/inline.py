"""Ko‘p tilli inline menyular."""

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.models import Block, Message, PremiumPlan
from services.i18n import LANG_NAMES, LANGUAGES, tr
from services.messaging import BotSettings, PAGE_SIZE
from services.premium import PremiumStatus
from services.plan_display import plan_label


class MessageAction(CallbackData, prefix="m"):
    action: str
    id: str
    page: int = 0


class Navigation(CallbackData, prefix="n"):
    action: str
    page: int = 0


class LanguageAction(CallbackData, prefix="l"):
    language: str


class PremiumAction(CallbackData, prefix="p"):
    action: str


class PlanAction(CallbackData, prefix="t"):
    action: str
    id: int
    revision: int = 0


class ReviewAction(CallbackData, prefix="v"):
    action: str
    id: str


class AdminAction(CallbackData, prefix="a"):
    action: str


def markup(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def nav_button(key: str, action: str, lang: str, page: int = 0) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=tr(key, lang), callback_data=Navigation(action=action, page=page).pack())


def home_keyboard(lang: str) -> InlineKeyboardMarkup:
    return markup([
        [nav_button("link", "link", lang), nav_button("inbox", "inbox", lang)],
        [nav_button("settings", "settings", lang), nav_button("blocks", "blocks", lang)],
        [nav_button("premium", "premium", lang)],
    ])


def settings_keyboard(lang: str, admin: bool) -> InlineKeyboardMarkup:
    rows = [[nav_button("language", "language", lang)]]
    if admin:
        rows.append([nav_button("admin", "admin", lang)])
    rows.append([nav_button("back", "home", lang)])
    return markup(rows)


def language_keyboard(lang: str) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=LANG_NAMES[code], callback_data=LanguageAction(language=code).pack())]
            for code in LANGUAGES]
    return markup(rows + [[nav_button("back", "settings", lang)]])


def admin_keyboard(lang: str, settings: BotSettings) -> InlineKeyboardMarkup:
    def button(key: str, action: str, value: str) -> list[InlineKeyboardButton]:
        return [InlineKeyboardButton(text=f"{tr(key, lang)} · {value}",
                                    callback_data=AdminAction(action=action).pack())]
    return markup([
        button("media_setting", "media", tr("on" if settings.media_enabled else "off", lang)),
        button("maintenance", "maintenance", tr("on" if settings.maintenance else "off", lang)),
        button("rate", "rate", str(settings.rate_limit)),
        [nav_button("requests", "requests", lang)],
        [nav_button("plans", "admin_plans", lang)],
        [nav_button("back", "settings", lang)],
    ])


def message_actions(message: Message, user_id: int, page: int = 0,
                    lang: str = "uz", premium: bool = False) -> InlineKeyboardMarkup:
    def button(key: str, action: str) -> InlineKeyboardButton:
        return InlineKeyboardButton(text=tr(key, lang), callback_data=MessageAction(
            action=action, id=message.id, page=page
        ).pack())
    rows = [[button("reply", "reply"), button("block", "block")]]
    if message.recipient_id == user_id:
        rows.append([button("report", "report")])
    if premium:
        rows.append([nav_button("history", "inbox", lang, page)])
    return markup(rows)


def navigation_row(action: str, page: int, has_next: bool) -> list[list[InlineKeyboardButton]]:
    row = []
    for label, target in (("⬅️", page - 1), ("➡️", page + 1)):
        if (label == "⬅️" and page > 0) or (label == "➡️" and has_next):
            row.append(InlineKeyboardButton(text=label, callback_data=Navigation(action=action, page=target).pack()))
    return [row] if row else []


def inbox_keyboard(messages: list[Message], user_id: int, page: int, has_next: bool,
                   lang: str = "uz") -> InlineKeyboardMarkup:
    rows = []
    for message in messages:
        direction = "📩" if message.recipient_id == user_id else "📤"
        preview = " ".join(message.body.split())[:35]
        if message.media:
            preview = f"{tr('media_' + message.media.kind, lang)} {preview}".strip()
        rows.append([InlineKeyboardButton(text=f"{direction} {preview}", callback_data=MessageAction(
            action="view", id=message.id, page=page
        ).pack())])
    return markup(rows + navigation_row("inbox", page, has_next))


def blocks_keyboard(blocks: list[Block], page: int, has_next: bool,
                    lang: str = "uz") -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"{tr('unblock', lang)} {page * PAGE_SIZE + i + 1}",
        callback_data=MessageAction(action="unblock", id=block.id, page=page).pack())]
        for i, block in enumerate(blocks)]
    return markup(rows + navigation_row("blocks", page, has_next))


def premium_keyboard(lang: str, status: PremiumStatus) -> InlineKeyboardMarkup:
    rows = []
    if status.active:
        rows.append([InlineKeyboardButton(text=tr("set_name", lang),
                    callback_data=PremiumAction(action="name").pack())])
        rows.append([nav_button("inbox", "inbox", lang)])
        if status.request_status != "pending":
            rows.append([nav_button("plans", "plans", lang)])
    elif status.request_status != "pending":
        rows.append([InlineKeyboardButton(text=tr("request_premium", lang),
                    callback_data=PremiumAction(action="plans").pack())])
    rows.append([nav_button("back", "home", lang)])
    return markup(rows)


def review_keyboard(requests, lang: str, page: int, more: bool) -> InlineKeyboardMarkup:
    rows = []
    for index, request in enumerate(requests):
        rows.append([InlineKeyboardButton(text=f"{page * 5 + index + 1} · {tr(key, lang)}",
                     callback_data=ReviewAction(action=action, id=request.id).pack())
                     for key, action in (("approve", "approve"), ("reject", "reject"))])
    return markup(rows + navigation_row("requests", page, more) + [[nav_button("back", "admin", lang)]])


def plans_keyboard(plans: list[PremiumPlan], lang: str, admin: bool = False) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(
        text=("" if not admin else ("✅ " if plan.enabled else "⏸ ")) + plan_label(plan.days, plan.price_uzs, lang),
        callback_data=PlanAction(action="manage" if admin else "select", id=plan.id).pack()
    )] for plan in plans]
    rows.append([nav_button("back", "admin" if admin else "premium", lang)])
    return markup(rows)


def plan_keyboard(plan: PremiumPlan, lang: str, admin: bool = False) -> InlineKeyboardMarkup:
    def button(key: str, action: str) -> list[InlineKeyboardButton]:
        return [InlineKeyboardButton(text=tr(key, lang), callback_data=PlanAction(
            action=action, id=plan.id, revision=plan.revision).pack())]
    if admin:
        rows = [button("edit_days", "days"), button("edit_price", "price"), button("toggle_plan", "toggle")]
    else:
        rows = [button("confirm_plan", "request")]
    rows.append([nav_button("back", "admin_plans" if admin else "plans", lang)])
    return markup(rows)
