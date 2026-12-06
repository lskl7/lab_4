from html import escape

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from city_guide.domain.geo import distance_km
from city_guide.domain.models import City, CityDetails, Country, Place, Settings

SEARCH = "🔎 Найти город"
RATING = "🏆 Рейтинг городов"
FAVORITES = "⭐ Избранное"
NEARBY = "📍 Ближайшие города"
SETTINGS = "⚙️ Настройки"
ABOUT = "ℹ️ О боте"
HOME = "🏠 Главное меню"
CANCEL = "↩️ Отмена"
NEAR_CITY = "🏙 Рядом с городом"
COORDINATES = "🧭 Ввести координаты"
WELCOME = (
    "🏙 <b>Городской гид</b>\n\n"
    "Привет! Помогу найти город, узнать о нём главное и "
    "выбрать, что посмотреть дальше.\n\n"
    "🔎 Ищи города по названию\n"
    "🏆 Сравнивай их по населению\n"
    "⭐ Сохраняй любимые места\n"
    "📍 Находи города поблизости\n\n"
    "Выбери действие на клавиатуре 👇"
)
ABOUT_TEXT = (
    "🏙 <b>О Городском гиде</b>\n\n"
    "Твой карманный справочник городов: население, "
    "описания, фотографии, местное время и интересные места.\n\n"
    "Настройки и избранное сохраняются после перезапуска. "
    "Рейтинги сравнивают население, а не качество жизни. "
    "Близость рассчитывается по прямой между координатами, не по дорогам.\n\n"
    "Справочные данные: GeoNames, лицензия CC BY 4.0. "
    "Описания и изображения — из статей Википедии через GeoNames; "
    "ссылки на статьи приведены в карточках. Сведения о местах могут быть устаревшими."
)
COUNTRY_NAMES = {
    "RU": "Россия",
    "BY": "Беларусь",
    "KZ": "Казахстан",
    "AM": "Армения",
    "GE": "Грузия",
    "US": "США",
    "DE": "Германия",
    "FR": "Франция",
    "GB": "Великобритания",
    "IT": "Италия",
    "ES": "Испания",
    "TR": "Турция",
}


def flag(code: str) -> str:
    return (
        "".join(chr(127397 + ord(letter)) for letter in code.upper())
        if len(code) == 2 and code.isascii() and code.isalpha()
        else "🌍"
    )


def country_label(code: str | None) -> str:
    return f"{flag(code)} {COUNTRY_NAMES.get(code, code)}" if code else "🌍 Весь мир"


def menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=SEARCH), KeyboardButton(text=RATING)],
            [KeyboardButton(text=FAVORITES), KeyboardButton(text=NEARBY)],
            [KeyboardButton(text=SETTINGS), KeyboardButton(text=ABOUT)],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Выбери действие или напиши название города",
    )


def cancel_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=CANCEL), KeyboardButton(text=HOME)]],
        resize_keyboard=True,
        input_field_placeholder="Например, Москва",
    )


def location_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=NEAR_CITY), KeyboardButton(text=COORDINATES)],
            [KeyboardButton(text=HOME)],
        ],
        resize_keyboard=True,
    )


def settings_text(value: Settings) -> str:
    return (
        "⚙️ <b>Твои настройки</b>\n\n"
        f"🌍 Страна поиска: <b>{escape(country_label(value.country))}</b>\n"
        f"🏆 Городов в рейтинге: <b>{value.limit}</b>\n\n"
        "Выбери, что изменить. Страна влияет на поиск и рейтинг; "
        "ближайшие города ищутся без границ."
    )


def settings_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🌍 Выбрать страну", callback_data="nav:countries"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔢 Размер рейтинга", callback_data="nav:limit"
                )
            ],
            [InlineKeyboardButton(text=HOME, callback_data="nav:home")],
        ]
    )














