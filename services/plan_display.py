"""Tariflarni foydalanuvchi tilida ko‘rsatish."""

from services.i18n import tr


def plan_label(days: int, price: int | None, lang: str, legacy: bool = False) -> str:
    unit = tr("currency", lang) if legacy else "Stars"
    amount = (f"{price:,}".replace(",", " ") + f" {unit}"
              if price is not None else tr("price_unset", lang))
    return f"⭐ {days} {tr('day_unit', lang)} · {amount}"


def stars_amount(plan) -> int | None:
    return plan.stars_price.amount if plan.stars_price else None
