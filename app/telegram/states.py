"""FSM state groups for admin flows."""
from aiogram.fsm.state import State, StatesGroup


class AddProduct(StatesGroup):
    name = State()
    aliases = State()
    price = State()
    stock = State()
    photo = State()
    description = State()


class EditProduct(StatesGroup):
    price = State()
    aliases = State()


class EditSetting(StatesGroup):
    text_value = State()      # greeting / shipping / fallback
    hours = State()
    limits = State()
    delays = State()
    keywords = State()


class ManualReply(StatesGroup):
    text = State()


class ImportExcel(StatesGroup):
    file = State()
