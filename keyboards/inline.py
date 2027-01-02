"""Ko‘p tilli inline menyular."""

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.models import Block, Message, PremiumPlan
from services.i18n import LANG_NAMES, LANGUAGES, tr
from services.messaging import BotSettings, FEATURES, FEATURE_MODES, MEDIA_KINDS, PAGE_SIZE
from services.premium import PremiumStatus
from services.plan_display import plan_label, stars_amount


class MessageAction(CallbackData, prefix="m"):
    """Xabar tugmalari uchun ixcham callback ma'lumotini belgilaydi."""
    action: str
    id: str
    page: int = 0


class ModerationAction(CallbackData, prefix="mod"):
    """Shikoyat va jazo tugmalari ma'lumotini belgilaydi."""
    action: str
    id: str
    limit: int = -1


class FeatureAction(CallbackData, prefix="feat"):
    """Funksiya ruxsatini o'zgartirish amalini belgilaydi."""
    kind: str
    mode: str


class AdminUserAction(CallbackData, prefix="au"):
    """Adminning foydalanuvchi bilan bog'liq amalini belgilaydi."""
    action: str
    code: str


class ModeAction(CallbackData, prefix="vis"):
    """Barcha xabarlar uchun ism ulashish tanlovini uzatadi."""
    share: bool


class LegacyModeAction(CallbackData, prefix="mode"):
    """Eski, faqat kelgusi xabarlarga tegishli tugmalarni ajratadi."""
    share: bool


class PermissionAction(CallbackData, prefix="ip"):
    """Eski ism so'roviga javobni uzatadi."""
    action: str
    id: str


class CreditAction(CallbackData, prefix="cr"):
    """Kunlik kredit limitini tanlash amalini uzatadi."""
    value: int


class Navigation(CallbackData, prefix="n"):
    """Menyu sahifasi va yo'nalishini uzatadi."""
    action: str
    page: int = 0


class LanguageAction(CallbackData, prefix="l"):
    """Tanlangan til kodini uzatadi."""
    language: str


class PremiumAction(CallbackData, prefix="p"):
    """Premium menyusidagi amalni uzatadi."""
    action: str


class PlanAction(CallbackData, prefix="t"):
    """Tarif amali va uning versiyasini uzatadi."""
    action: str
    id: int
    revision: int = 0


class ReviewAction(CallbackData, prefix="v"):
    """Premium so'rovini ko'rib chiqish qarorini uzatadi."""
    action: str
    id: str


class MediaPolicyAction(CallbackData, prefix="y"):
    """Media ruxsati o'zgartiriladigan turni uzatadi."""
    kind: str


class AdminAction(CallbackData, prefix="a"):
    """Umumiy admin sozlamasi amalini uzatadi."""
    action: str


def markup(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    """Tugma qatorlaridan inline klaviatura yaratadi."""
    return InlineKeyboardMarkup(inline_keyboard=rows)


def nav_button(key: str, action: str, lang: str, page: int = 0) -> InlineKeyboardButton:
    """Tarjima qilingan navigatsiya tugmasini yaratadi."""
    return InlineKeyboardButton(text=tr(key, lang), callback_data=Navigation(action=action, page=page).pack())


def home_keyboard(lang: str, admin: bool = False) -> InlineKeyboardMarkup:
    """Asosiy menyu tugmalarini tuzadi."""
    rows = [
        [nav_button("link", "link", lang)],
        [nav_button("settings", "settings", lang), nav_button("blocks", "blocks", lang)],
        [nav_button("premium", "premium", lang)],
    ]
    if admin:
        rows.append([nav_button("admin", "admin", lang)])
    return markup(rows)


def settings_keyboard(lang: str, admin: bool) -> InlineKeyboardMarkup:
    """rows = [[nav_button("language", "language", lang)], [nav_button("privacy", "privacy", lang)],
            [nav_button("guide", "guide", lang)]]"""
    rows = [[nav_button("language", "language", lang)], [nav_button("guide", "guide", lang)]]
    rows.append([nav_button("back", "home", lang)])
    return markup(rows)


def language_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Til tanlash tugmalarini tuzadi."""
    rows = [[InlineKeyboardButton(text=LANG_NAMES[code], callback_data=LanguageAction(language=code).pack())]
            for code in LANGUAGES]
    return markup(rows + [[nav_button("back", "settings", lang)]])


def admin_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Admin paneli bo'limlarini tuzadi."""
    return markup([
        [nav_button("admin_users", "admin_users", lang)],
        [nav_button("admin_functions", "admin_functions", lang)],
        [nav_button("plans", "admin_plans", lang)],
        [nav_button("requests", "requests", lang)],
        [nav_button("reports", "reports", lang)],
        [nav_button("credit_setting", "credit_setting", lang)],
        [nav_button("admin_general", "admin_general", lang)],
        [nav_button("back", "home", lang)],
    ])


def admin_users_keyboard(lang, page=0, more=False, premium=False, users=None):
    """Admin uchun foydalanuvchilar menyusini tuzadi."""
    if users is None:
        return markup([[nav_button("active_users", "active_users", lang)],
                       [nav_button("premium_users", "premium_users", lang)],
                       [nav_button("last_transactions", "transactions", lang)],
                       [nav_button("back", "admin", lang)]])
    rows = [[InlineKeyboardButton(text=f"{page * 5 + i + 1} · {telegram_id}",
                callback_data=AdminUserAction(action="view", code=code).pack())]
            for i, (code, _expiry, telegram_id) in enumerate(users)]
    action = "premium_users" if premium else "active_users"
    return markup(rows + navigation_row(action, page, more) + [[nav_button("back", "admin_users", lang)]])


def admin_user_keyboard(lang, code):
    """Foydalanuvchiga Premium sovg'a qilish tugmalarini tuzadi."""
    return markup([[InlineKeyboardButton(text=f"🎁 {days} {tr('day_unit', lang)}",
                 callback_data=AdminUserAction(action=f"gift{days}", code=code).pack())]
                 for days in (1, 7, 30)] + [[nav_button("back", "admin_users", lang)]])


def feature_list_keyboard(lang, modes, page=0):
    # Eight items plus pagination and back fit within ten rows.
    """Funksiyalar ro'yxatini sahifalab ko'rsatadi."""
    page_size = 8
    kinds = FEATURES[page * page_size:(page + 1) * page_size]
    rows = [[nav_button("feature_" + kind, "feature_" + kind, lang)] for kind in kinds]
    return markup(rows + navigation_row("admin_functions", page, (page + 1) * page_size < len(FEATURES))
                  + [[nav_button("back", "admin", lang)]])


def feature_mode_keyboard(lang, kind, current):
    """Funksiya uchun ruxsat rejimi tugmalarini tuzadi."""
    return markup([[InlineKeyboardButton(text=("✅ " if mode == current else "") + tr("feature_" + mode, lang),
                   callback_data=FeatureAction(kind=kind, mode=mode).pack())]
                   for mode in FEATURE_MODES if (not kind.startswith("name_") and kind != "block") or mode != "all"]
                  + [[nav_button("back", "admin_functions", lang)]])


def admin_general_keyboard(lang: str, settings: BotSettings) -> InlineKeyboardMarkup:
    """Umumiy sozlamalarni o'zgartirish tugmalarini tuzadi."""
    def button(key: str, action: str, value: str) -> list[InlineKeyboardButton]:
        """Joriy menyu uchun tarjima qilingan amal tugmasini yaratadi."""
        return [InlineKeyboardButton(text=f"{tr(key, lang)} · {value}",
                                    callback_data=AdminAction(action=action).pack())]
    return markup([
        button("media_setting", "media", tr("on" if settings.media_enabled else "off", lang)),
        button("maintenance", "maintenance", tr("on" if settings.maintenance else "off", lang)),
        button("rate", "rate", str(settings.rate_limit)),
        [nav_button("back", "admin", lang)],
    ])


def sent_reply_keyboard(message_id: str, lang: str) -> InlineKeyboardMarkup:
    """Yuborish tasdig'i uchun Javob tugmasini yaratadi."""
    return markup([[InlineKeyboardButton(text=tr("reply", lang),
        callback_data=MessageAction(action="reply", id=message_id).pack())]])


def message_actions(message: Message, user_id: int, page: int = 0,
                    lang: str = "uz", premium: bool = False, expanded: bool = False) -> InlineKeyboardMarkup | None:
    """Kelgan xabar uchun ixcham yoki kengaytirilgan tugmalarni tuzadi."""
    if message.recipient_id != user_id:
        return None

    def button(key: str, action: str) -> InlineKeyboardButton:
        """Joriy menyu uchun tarjima qilingan amal tugmasini yaratadi."""
        return InlineKeyboardButton(text=tr(key, lang), callback_data=MessageAction(
            action=action, id=message.id, page=page
        ).pack())

    if expanded:
        return markup([[button("back", "actions"), button("report", "report"), button("block", "block")],
                       [button("reveal_name", "reveal")]])
    return markup([[button("reply", "reply")], [button("more", "more")]])


def navigation_row(action: str, page: int, has_next: bool) -> list[list[InlineKeyboardButton]]:
    """Sahifalar orasida o'tish tugmalarini yaratadi."""
    row = []
    for label, target in (("⬅️", page - 1), ("➡️", page + 1)):
        if (label == "⬅️" and page > 0) or (label == "➡️" and has_next):
            row.append(InlineKeyboardButton(text=label, callback_data=Navigation(action=action, page=target).pack()))
    return [row] if row else []


def block_evidence_text(block: Block, lang: str) -> str:
    """Bloklashga sabab bo'lgan xabarni ko'rsatish uchun matn tuzadi."""
    if not block.evidence:
        return tr("block_no_evidence", lang)
    message = block.evidence.message
    media = tr("media_" + message.media.kind, lang) if message.media else ""
    return "\n".join(part for part in (media, message.body) if part) or tr("block_no_evidence", lang)


def blocks_keyboard(blocks: list[Block], page: int, has_next: bool,
                    lang: str = "uz") -> InlineKeyboardMarkup:
    """Bloklanganlar ro'yxati tugmalarini tuzadi."""
    rows = [[InlineKeyboardButton(text="🚫 " + " ".join(block_evidence_text(block, lang).split())[:45],
        callback_data=MessageAction(action="block_view", id=block.id, page=page).pack())]
        for block in blocks]
    return markup(rows + navigation_row("blocks", page, has_next) + [[nav_button("back", "home", lang)]])


def block_detail_keyboard(block: Block, page: int, lang: str) -> InlineKeyboardMarkup:
    """Blokni bekor qilish va orqaga qaytish tugmalarini tuzadi."""
    return markup([[InlineKeyboardButton(text=tr("unblock", lang),
        callback_data=MessageAction(action="unblock", id=block.id, page=page).pack())],
        [nav_button("back", "blocks", lang, page)]])


def contact_row(lang: str, username: str | None) -> list[list[InlineKeyboardButton]]:
    """Admin bilan bog'lanish havolasi tugmasini yaratadi."""
    if not username:
        return []
    return [[InlineKeyboardButton(text=tr("admin_contact", lang), url=f"https://t.me/{username}")]]


def premium_keyboard(lang: str, status: PremiumStatus, admin_username: str | None = None) -> InlineKeyboardMarkup:
    """Premium holatiga mos menyuni tuzadi."""
    rows = []
    if status.active:
        rows.append([InlineKeyboardButton(text=tr("set_name", lang),
                    callback_data=PremiumAction(action="name").pack())])

    rows.append([InlineKeyboardButton(text=tr("stars_method", lang), callback_data=PremiumAction(action="stars_plans").pack()),
                 InlineKeyboardButton(text=tr("admin_method", lang), callback_data=PremiumAction(action="grant_plans").pack())])
    rows.extend(contact_row(lang, admin_username))
    rows.append([nav_button("back", "home", lang)])
    return markup(rows)


def review_keyboard(requests, lang: str, page: int, more: bool) -> InlineKeyboardMarkup:
    """Premium so'rovlarini tasdiqlash va rad etish tugmalarini tuzadi."""
    rows = []
    for index, request in enumerate(requests):
        rows.append([InlineKeyboardButton(text=f"{page * 5 + index + 1} · {tr(key, lang)}",
                     callback_data=ReviewAction(action=action, id=request.id).pack())
                     for key, action in (("approve", "approve"), ("reject", "reject"))])
    return markup(rows + navigation_row("requests", page, more) + [[nav_button("back", "admin", lang)]])


def plans_keyboard(plans: list[PremiumPlan], lang: str, admin: bool = False, method: str = "both") -> InlineKeyboardMarkup:
    """Tarif tanlash tugmalarini tuzadi."""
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
    """Tanlangan tarifga mos amallarni ko'rsatadi."""
    def button(key: str, action: str) -> list[InlineKeyboardButton]:
        """Joriy menyu uchun tarjima qilingan amal tugmasini yaratadi."""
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
    """Premium so'rovini tasdiqlash yoki rad etish tugmalarini yaratadi."""
    return markup([[InlineKeyboardButton(text=tr(key, lang),
                   callback_data=ReviewAction(action=action, id=request_id).pack())
                   for key, action in (("approve", "approve"), ("reject", "reject"))]])



def media_access_keyboard(policies: dict[str, str], lang: str) -> InlineKeyboardMarkup:
    """Media turlari uchun ruxsat tugmalarini tuzadi."""
    rows = [[InlineKeyboardButton(
        text=f"{tr('media_' + kind, lang)} · {tr('media_' + policies[kind], lang)}",
        callback_data=MediaPolicyAction(kind=kind).pack()
    )] for kind in MEDIA_KINDS]
    return markup(rows + [[nav_button("back", "admin", lang)]])


def credit_keyboard(lang: str, limit: int) -> InlineKeyboardMarkup:
    """Kunlik kredit limitini tanlash tugmalarini tuzadi."""
    from services.credits import LIMITS
    return markup([[InlineKeyboardButton(
        text=("✅ " if value == limit else "") + ("∞" if value == -1 else str(value)),
        callback_data=CreditAction(value=value).pack())] for value in LIMITS]
        + [[nav_button("back", "admin", lang)]])


def permission_keyboard(message_id: str, lang: str) -> InlineKeyboardMarkup:
    """Eski ism so'rovini tasdiqlash tugmalarini tuzadi."""
    return markup([[InlineKeyboardButton(text=tr(key, lang),
        callback_data=PermissionAction(action=action, id=message_id).pack())]
        for key, action in (("permit_name", "yes"), ("deny_name", "no"))])


def mode_keyboard(lang: str, share_name: bool) -> InlineKeyboardMarkup:
    """Ism ulashish rejimini tanlash tugmalarini tuzadi."""
    return markup([[InlineKeyboardButton(
        text=("✅ " if share == share_name else "") + tr(key, lang),
        callback_data=ModeAction(share=share).pack())]
        for share, key in ((False, "mode_anonymous"), (True, "mode_shared"))]
        + [[nav_button("back", "settings", lang)]])


def report_notice_keyboard(message_id, lang):
    """Yangi shikoyatni ochish tugmasini yaratadi."""
    return markup([[InlineKeyboardButton(text=tr("review_report", lang),
                   callback_data=ModerationAction(action="view", id=message_id).pack())]])


def report_list_keyboard(reports, lang, page, more):
    """Shikoyatlar ro'yxatini sahifalab ko'rsatadi."""
    rows = [[InlineKeyboardButton(text=f"⚑ {page * 5 + i + 1} · {r.created_at:%m-%d %H:%M}",
             callback_data=ModerationAction(action="view", id=r.message_id).pack())]
            for i, r in enumerate(reports)]
    return markup(rows + navigation_row("reports", page, more) + [[nav_button("back", "admin", lang)]])


def report_decision_keyboard(message_id, lang, has_media=False, pending=True):
    """Shikoyat bo'yicha qaror va media ko'rish tugmalarini tuzadi."""
    rows = [[InlineKeyboardButton(text=tr(key, lang),
        callback_data=ModerationAction(action=action, id=message_id).pack())]
        for key, action in ((("dismiss_report", "dismiss"), ("take_action", "limits")) if pending else ())]
    if has_media:
        rows.append([InlineKeyboardButton(text=tr("preview_media", lang),
            callback_data=ModerationAction(action="media", id=message_id).pack())])
    rows.append([nav_button("back", "reports", lang)])
    return markup(rows)


def sanction_limit_keyboard(message_id, lang):
    """Kunlik jazo limitlarini tanlash tugmalarini tuzadi."""
    from services.moderation import DAILY_LIMITS
    return markup([[InlineKeyboardButton(text=f"{n} / {tr('day_unit', lang)}",
        callback_data=ModerationAction(action="confirm", id=message_id, limit=n).pack())]
        for n in DAILY_LIMITS] + [[InlineKeyboardButton(text=tr("back", lang),
        callback_data=ModerationAction(action="view", id=message_id).pack())]])


def sanction_confirm_keyboard(message_id, limit, lang):
    """Jazoni tasdiqlash tugmasini yaratadi."""
    return markup([[InlineKeyboardButton(text=tr("apply_sanction", lang),
        callback_data=ModerationAction(action="apply", id=message_id, limit=limit).pack())],
        [InlineKeyboardButton(text=tr("back", lang),
        callback_data=ModerationAction(action="limits", id=message_id).pack())]])
