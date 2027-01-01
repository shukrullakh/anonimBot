from aiogram.fsm.state import State, StatesGroup


class Compose(StatesGroup):
    text = State()
    confirm = State()


class PremiumName(StatesGroup):
    text = State()


class PlanEdit(StatesGroup):
    value = State()


class PaymentSupport(StatesGroup):
    text = State()
