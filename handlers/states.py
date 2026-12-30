from aiogram.fsm.state import State, StatesGroup


class Compose(StatesGroup):
    text = State()
