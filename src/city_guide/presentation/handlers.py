import asyncio
import logging
import sqlite3
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
)

from city_guide.application.service import CityService
from city_guide.domain.geo import distance_km, parse_coordinates
from city_guide.domain.models import City, CityGuideError, ValidationError
from city_guide.presentation import views

LOGGER = logging.getLogger(__name__)


class SearchForm(StatesGroup):
    query = State()


class NearbyForm(StatesGroup):
    city = State()
    coordinates = State()


def user_id(message: Message) -> int:
    if message.from_user is None:
        raise ValidationError("Открой личный чат с ботом, чтобы продолжить.")
    return message.from_user.id


async def start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(views.WELCOME, reply_markup=views.menu())


async def home(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "🏠 <b>Главное меню</b>\n\nКуда отправимся дальше?", reply_markup=views.menu()
    )
























































