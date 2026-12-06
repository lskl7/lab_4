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


def countries_keyboard(
    countries: list[Country], page: int, selected: str | None
) -> InlineKeyboardMarkup:
    size = 12
    pages = max(1, (len(countries) + size - 1) // size)
    page = max(0, min(page, pages - 1))
    rows = [
        [
            InlineKeyboardButton(
                text=("✅ " if selected is None else "") + "🌍 Весь мир",
                callback_data="country:ALL",
            )
        ]
    ]
    buttons = [
        InlineKeyboardButton(
            text=("✅ " if c.code == selected else "") + f"{flag(c.code)} {c.name}",
            callback_data=f"country:{c.code}",
        )
        for c in countries[page * size : (page + 1) * size]
    ]
    rows.extend([buttons[i : i + 2] for i in range(0, len(buttons), 2)])
    nav = []
    if page:
        nav.append(
            InlineKeyboardButton(text="⬅️ Назад", callback_data=f"countries:{page - 1}")
        )
    if page + 1 < pages:
        nav.append(
            InlineKeyboardButton(text="Дальше ➡️", callback_data=f"countries:{page + 1}")
        )
    if nav:
        rows.append(nav)
    rows.append(
        [InlineKeyboardButton(text="⚙️ К настройкам", callback_data="nav:settings")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def limit_keyboard(selected: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=("✅ " if value == selected else "") + str(value),
                    callback_data=f"limit:{value}",
                )
                for value in (3, 5, 10)
            ],
            [InlineKeyboardButton(text="⚙️ К настройкам", callback_data="nav:settings")],
        ]
    )


def city_keyboard(city: City, saved: bool = False) -> InlineKeyboardMarkup:
    action, label = (
        ("del", "⭐ Убрать из избранного") if saved else ("add", "⭐ В избранное")
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏛 Интересные места", callback_data=f"places:{city.geoname_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text=label, callback_data=f"favorite:{action}:{city.geoname_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="📍 Города рядом", callback_data=f"near:{city.geoname_id}"
                ),
                InlineKeyboardButton(
                    text="🗺 На карте",
                    url=f"https://www.openstreetmap.org/?mlat={city.latitude}&mlon={city.longitude}#map=12/{city.latitude}/{city.longitude}",
                ),
            ],
        ]
    )


def choices_keyboard(
    cities: list[City], action: str = "city", distances: list[float] | None = None
) -> InlineKeyboardMarkup:
    rows = []
    for i, city in enumerate(cities):
        detail = (
            f" · {distances[i]:.1f} км"
            if distances is not None
            else f" · {city.region}"
            if city.region and city.region != city.name
            else ""
        )
        label = f"{flag(city.country_code)} {city.name}{detail}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=label[:90], callback_data=f"{action}:{city.geoname_id}"
                )
            ]
        )
    rows.append([InlineKeyboardButton(text=HOME, callback_data="nav:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def favorites_keyboard(
    cities: list[City], page: int, total: int
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{flag(c.country_code)} {c.name}",
                callback_data=f"city:{c.geoname_id}",
            )
        ]
        for c in cities
    ]
    nav = []
    if page:
        nav.append(
            InlineKeyboardButton(text="⬅️ Назад", callback_data=f"favorites:{page - 1}")
        )
    if (page + 1) * 5 < total:
        nav.append(
            InlineKeyboardButton(text="Дальше ➡️", callback_data=f"favorites:{page + 1}")
        )
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text=SEARCH, callback_data="nav:search")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def card(city: City, details: CityDetails | None = None) -> str:
    population = (
        f"{city.population:,}".replace(",", " ")
        if city.population is not None
        else "нет данных"
    )
    region = (
        f"📌 Регион: {escape(city.region)}\n"
        if city.region and city.region != city.name
        else ""
    )
    text = (
        f"🏙 <b>{escape(city.name)}</b>\n"
        f"{flag(city.country_code)} {escape(city.country)}\n\n"
        f"{region}👥 Население: <b>{population}</b>\n"
        f"🌐 Координаты: {city.latitude:.4f}, {city.longitude:.4f}\n"
        f"🕒 Часовой пояс: {escape(city.timezone)}"
    )

    if details is not None:
        if details.local_time:
            text += f"\n🕰 Местное время: <b>{escape(details.local_time)}</b>"
        if details.sunrise or details.sunset:
            text += "\n🌅 Восход: " + escape(details.sunrise or "нет данных")
            text += "\n🌇 Закат: " + escape(details.sunset or "нет данных")
            text += "\n<i>Время указано по местному часовому поясу.</i>"
        else:
            text += "\n🌅 Восход и закат: нет данных на сегодня"
        if details.article:
            if details.article.summary:
                text += "\n\n📝 " + escape(details.article.summary)
            text += (
                f'\n<a href="{escape(details.article.url, quote=True)}">'
                "Читать в Википедии</a>"
            )
    return text


def places_text(city: City, places: list[Place]) -> str:
    lines = [f"🏛 <b>Интересные места · {escape(city.name)}</b>", ""]
    if not places:
        lines.append("Пока нет описаний мест поблизости для этого города.")
    for i, place in enumerate(places, 1):
        distance = distance_km(
            city.latitude, city.longitude, place.latitude, place.longitude
        )
        lines.append(
            f'{i}. <a href="{escape(place.url, quote=True)}">'
            f"{escape(place.title)}</a> · {distance:.1f} км"
        )
        if place.summary:
            lines.append(
                escape(place.summary[:220]) + ("…" if len(place.summary) > 220 else "")
            )
        lines.append("")
    lines.append(
        "📚 Статьи Википедии поблизости. Расстояния — от центра города по прямой."
    )
    return "\n".join(lines)
