"""Ko‘p tilli inline menyular."""

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.models import Block, Message, PremiumPlan
from services.i18n import LANG_NAMES, LANGUAGES, tr
from services.messaging import BotSettings, MEDIA_KINDS, PAGE_SIZE
from services.premium import PremiumStatus
from services.plan_display import plan_label, stars_amount


class MessageAction(CallbackData, prefix="m"):
    action: str
    id: str
    page: int = 0


class SendChoice(CallbackData, prefix="c"):
    action: str
    nonce: str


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


class MediaPolicyAction(CallbackData, prefix="y"):
    kind: str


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
        [nav_button("media_access", "media_access", lang)],
        [nav_button("requests", "requests", lang)],
        [nav_button("plans", "admin_plans", lang)],
        [nav_button("back", "settings", lang)],
    ])


def send_choice_keyboard(lang: str, nonce: str) -> InlineKeyboardMarkup:
    return markup([[InlineKeyboardButton(text=tr(key, lang),
        callback_data=SendChoice(action=action, nonce=nonce).pack())]
        for key, action in (("send_anon", "anon"), ("send_name", "name"), ("cancel_send", "cancel"))])


def message_actions(message: Message, user_id: int, page: int = 0,
                    lang: str = "uz", premium: bool = False) -> InlineKeyboardMarkup:
    def button(key: str, action: str) -> InlineKeyboardButton:
        return InlineKeyboardButton(text=tr(key, lang), callback_data=MessageAction(
            action=action, id=message.id, page=page
        ).pack())
    rows = [[button("reply", "reply"), button("block", "block")]]
    if message.recipient_id == user_id:
        rows.append([button("report", "report")])
        if premium and message.identity is not None:
            rows.append([button("reveal_name", "reveal")])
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


def contact_row(lang: str, username: str | None) -> list[list[InlineKeyboardButton]]:
    if not username:
        return []
    return [[InlineKeyboardButton(text=tr("admin_contact", lang), url=f"https://t.me/{username}")]]


def premium_keyboard(lang: str, status: PremiumStatus, admin_username: str | None = None) -> InlineKeyboardMarkup:
    rows = []
    if status.active:
        rows.append([InlineKeyboardButton(text=tr("set_name", lang),
                    callback_data=PremiumAction(action="name").pack())])
        rows.append([nav_button("inbox", "inbox", lang)])
    rows.append([InlineKeyboardButton(text=tr("stars_method", lang), callback_data=PremiumAction(action="stars_plans").pack()),
                 InlineKeyboardButton(text=tr("admin_method", lang), callback_data=PremiumAction(action="grant_plans").pack())])
    rows.extend(contact_row(lang, admin_username))
    rows.append([nav_button("back", "home", lang)])
    return markup(rows)


def review_keyboard(requests, lang: str, page: int, more: bool) -> InlineKeyboardMarkup:
    rows = []
    for index, request in enumerate(requests):
        rows.append([InlineKeyboardButton(text=f"{page * 5 + index + 1} · {tr(key, lang)}",
                     callback_data=ReviewAction(action=action, id=request.id).pack())
                     for key, action in (("approve", "approve"), ("reject", "reject"))])
    return markup(rows + navigation_row("requests", page, more) + [[nav_button("back", "admin", lang)]])


def plans_keyboard(plans: list[PremiumPlan], lang: str, admin: bool = False, method: str = "both") -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(
        text=(f"⭐ {plan.days} {tr('day_unit', lang)}" if method == "grant" and not admin
              else plan_label(plan.days, stars_amount(plan), lang)) + (("" if not admin else (" ✅" if plan.enabled else " ⏸"))),
        callback_data=PlanAction(action="manage" if admin else
                                  {"both": "select", "stars": "select_stars", "grant": "select_grant"}[method],
                                  id=plan.id).pack()
    )] for plan in plans]
    rows.append([nav_button("back", "admin" if admin else "premium", lang)])
    return markup(rows)


def plan_keyboard(plan: PremiumPlan, lang: str, admin: bool = False, method: str = "both",
                  admin_username: str | None = None) -> InlineKeyboardMarkup:
    def button(key: str, action: str) -> list[InlineKeyboardButton]:
        return [InlineKeyboardButton(text=tr(key, lang), callback_data=PlanAction(
            action=action, id=plan.id, revision=plan.revision).pack())]
    if admin:
        rows = [button("edit_days", "days"), button("edit_price", "price"), button("toggle_plan", "toggle")]
    else:
        rows = []
        if method != "grant" and stars_amount(plan) is not None:
            rows.append(button("agree_pay", "request"))
        if method != "stars":
            rows.append(button("admin_method", "grant"))
            rows.extend(contact_row(lang, admin_username))
    if not admin and method in ("grant", "stars"):
        rows.append([InlineKeyboardButton(text=tr("back", lang),
                    callback_data=PremiumAction(action=f"{method}_plans").pack())])
    else:
        rows.append([nav_button("back", "admin_plans" if admin else "plans", lang)])
    return markup(rows)



def grant_review_keyboard(request_id: str, lang: str) -> InlineKeyboardMarkup:
    return markup([[InlineKeyboardButton(text=tr(key, lang),
                   callback_data=ReviewAction(action=action, id=request_id).pack())
                   for key, action in (("approve", "approve"), ("reject", "reject"))]])



def media_access_keyboard(policies: dict[str, str], lang: str) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(
        text=f"{tr('media_' + kind, lang)} · {tr('media_' + policies[kind], lang)}",
        callback_data=MediaPolicyAction(kind=kind).pack()
    )] for kind in MEDIA_KINDS]
    return markup(rows + [[nav_button("back", "admin", lang)]])
