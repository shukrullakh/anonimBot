"""Telegram suhbatlaridagi vaqtinchalik yozish holatlari."""

from aiogram.fsm.state import State, StatesGroup


class Compose(StatesGroup):
    """Anonim xabar yozish holatini belgilaydi."""
    text = State()


class PremiumName(StatesGroup):
    """Premium nomini kiritish holatini belgilaydi."""
    text = State()


class PlanEdit(StatesGroup):
    """Tarif qiymatini tahrirlash holatini belgilaydi."""
    value = State()


class PaymentSupport(StatesGroup):
    """To'lov bo'yicha yordam matnini kiritish holatini belgilaydi."""
    text = State()
