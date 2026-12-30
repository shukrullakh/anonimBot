"""Tariflarni foydalanuvchi tilida ko‘rsatish."""

from services.i18n import tr


def plan_label(days: int, price: int | None, lang: str) -> str:
    amount = (f"{price:,}".replace(",", " ") + f" {tr('currency', lang)}"
              if price is not None else tr("price_unset", lang))
    return f"{days} {tr('day_unit', lang)} · {amount}"
