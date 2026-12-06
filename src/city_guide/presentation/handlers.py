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


async def begin_search(message: Message, state: FSMContext) -> None:
    await state.set_state(SearchForm.query)
    await message.answer(
        "🔎 <b>Какой город ищем?</b>\n\nНапиши название, например "
        "<b>Москва</b> или <b>Париж</b>. Сначала найду точные "
        "совпадения.",
        reply_markup=views.cancel_menu(),
    )


async def show_city(
    message: Message, city: City, service: CityService, uid: int
) -> None:
    saved = any(
        item.geoname_id == city.geoname_id for item in service.users.favorites(uid)
    )
    details = await service.details(city)
    if details.article and details.article.thumbnail:
        try:
            await asyncio.wait_for(
                message.answer_photo(photo=details.article.thumbnail), timeout=8
            )
        except (TelegramAPIError, TimeoutError):
            LOGGER.warning("Не удалось отправить миниатюру города.")
    await message.answer(
        views.card(city, details),
        reply_markup=views.city_keyboard(city, saved),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def search(message: Message, state: FSMContext, service: CityService) -> None:
    cities = await service.search(user_id(message), message.text or "")
    await state.clear()
    if not cities:
        await message.answer(
            "🔎 <b>Такой город пока не нашёл</b>\n\nПроверь название или "
            "выбери другую страну в настройках.",
            reply_markup=views.menu(),
        )
        return
    await message.answer("🔎 <b>Результат поиска</b>", reply_markup=views.menu())
    if len(cities) == 1:
        await show_city(message, cities[0], service, user_id(message))
    else:
        await message.answer(
            "🏙 <b>Есть несколько подходящих городов</b>\n\nВыбери "
            "нужный вариант. Флаг и регион помогут их различить.",
            reply_markup=views.choices_keyboard(cities),
        )


async def top(message: Message, state: FSMContext, service: CityService) -> None:
    await state.clear()
    value = service.users.settings(user_id(message))
    cities = await service.top(user_id(message))
    if not cities:
        await message.answer(
            "🏆 Рейтинг для этой страны пока недоступен. Попробуй "
            "выбрать другую страну.",
            reply_markup=views.menu(),
        )
        return
    lines = [
        "🏆 <b>Города по населению</b>",
        escape(views.country_label(value.country)),
        "",
    ]
    for i, city in enumerate(cities, 1):
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i}.")
        population = (
            f"{city.population:,}".replace(",", " ")
            if city.population is not None
            else "нет данных"
        )
        lines.append(f"{medal} <b>{escape(city.name)}</b> · {population}")
    lines.extend(["", "Нажми на город, чтобы открыть карточку 👇"])
    await message.answer("\n".join(lines), reply_markup=views.choices_keyboard(cities))


async def settings(message: Message, state: FSMContext, service: CityService) -> None:
    await state.clear()
    await message.answer(
        views.settings_text(service.users.settings(user_id(message))),
        reply_markup=views.settings_keyboard(),
    )


async def show_favorites(
    message: Message, service: CityService, uid: int, page: int = 0
) -> None:
    cities = service.users.favorites(uid)
    if not cities:
        await message.answer(
            "⭐ <b>Здесь будут любимые города</b>\n\nНайди город и нажми "
            "«⭐ В избранное» под его карточкой.",
            reply_markup=views.menu(),
        )
        return
    pages = (len(cities) + 4) // 5
    page = max(0, min(page, pages - 1))
    await message.answer(
        f"⭐ <b>Твоё избранное</b>\n\nГородов: {len(cities)} · "
        f"Страница {page + 1} из {pages}\n"
        "Выбери город, чтобы открыть карточку.",
        reply_markup=views.favorites_keyboard(
            cities[page * 5 : (page + 1) * 5], page, len(cities)
        ),
    )


async def favorites(message: Message, state: FSMContext, service: CityService) -> None:
    await state.clear()
    await show_favorites(message, service, user_id(message))


async def about(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        views.ABOUT_TEXT,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🌐 Справочные данные", url="https://www.geonames.org/"
                    )
                ],
                [InlineKeyboardButton(text=views.HOME, callback_data="nav:home")],
            ]
        ),
    )


async def begin_nearby(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "📍 <b>Найдём города поблизости</b>\n\nОтправь геолокацию через скрепку 📎, "
        "выбери город или введи координаты.\n\n💻 На компьютере "
        "удобнее выбрать «🏙 Рядом с городом» или «🧭 Ввести "
        "координаты».",
        reply_markup=views.location_menu(),
    )


async def begin_nearby_city(message: Message, state: FSMContext) -> None:
    await state.set_state(NearbyForm.city)
    await message.answer(
        "🏙 <b>Рядом с каким городом искать?</b>\n\nНапиши его "
        "название. Например, Москва.",
        reply_markup=views.cancel_menu(),
    )


async def begin_coordinates(message: Message, state: FSMContext) -> None:
    await state.set_state(NearbyForm.coordinates)
    await message.answer(
        "🧭 <b>Введи координаты</b>\n\nСначала широту, затем "
        "долготу.\nПример: <code>55.75, 37.61</code>\n\nМожно "
        "скопировать координаты из приложения карт.",
        reply_markup=views.cancel_menu(),
    )


async def show_nearby(
    message: Message,
    service: CityService,
    latitude: float,
    longitude: float,
    exclude: int | None = None,
) -> None:
    cities = [
        city
        for city in await service.nearest(latitude, longitude)
        if city.geoname_id != exclude
    ]
    await message.answer("📍 <b>Поиск поблизости</b>", reply_markup=views.menu())
    if not cities:
        await message.answer(
            "🧭 <b>Рядом пока нет подходящих городов</b>\n\nПопробуй "
            "выбрать другую точку. Ищу города из справочника в "
            "радиусе до 300 км."
        )
        return
    distances = [
        distance_km(latitude, longitude, city.latitude, city.longitude)
        for city in cities
    ]
    await message.answer(
        "📍 <b>Города поблизости</b>\n\nРасстояния указаны по "
        "прямой, до центра города. Выбери город, чтобы узнать о "
        "нём больше.",
        reply_markup=views.choices_keyboard(cities, distances=distances),
    )


async def location(message: Message, state: FSMContext, service: CityService) -> None:
    if message.location is None:
        return
    await show_nearby(
        message, service, message.location.latitude, message.location.longitude
    )
    await state.clear()


async def coordinates(
    message: Message, state: FSMContext, service: CityService
) -> None:
    latitude, longitude = parse_coordinates(message.text or "")
    await show_nearby(message, service, latitude, longitude)
    await state.clear()


async def nearby_city(
    message: Message, state: FSMContext, service: CityService
) -> None:
    cities = await service.search(user_id(message), message.text or "")
    if not cities:
        await message.answer(
            "🔎 Город не найден. Попробуй другое название или измени "
            "страну в настройках.",
            reply_markup=views.cancel_menu(),
        )
        return
    await state.clear()
    await message.answer(
        "🏙 <b>Выбери точку поиска</b>\n\nНажми на город, рядом с которым будем искать.",
        reply_markup=views.choices_keyboard(cities, action="near"),
    )


async def navigation_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await state.clear()
    destination = query.data.split(":", 1)[1]
    if destination == "home":
        await home(query.message, state)
    elif destination == "search":
        await begin_search(query.message, state)
    elif destination == "settings":
        await query.message.edit_text(
            views.settings_text(service.users.settings(query.from_user.id)),
            reply_markup=views.settings_keyboard(),
        )
    elif destination == "countries":
        await show_countries(query, service, 0)
    elif destination == "limit":
        selected = service.users.settings(query.from_user.id).limit
        await query.message.edit_text(
            "🔢 <b>Сколько городов показывать в рейтинге?</b>\n\nВыбери "
            "удобный размер списка.",
            reply_markup=views.limit_keyboard(selected),
        )


async def show_countries(query: CallbackQuery, service: CityService, page: int) -> None:
    if not isinstance(query.message, Message):
        return
    countries = await service.countries()
    views.COUNTRY_NAMES.update({country.code: country.name for country in countries})
    await query.message.edit_text(
        "🌍 <b>Где будем искать?</b>\n\nВыбери страну или весь мир. "
        "На следующей странице есть ещё варианты.",
        reply_markup=views.countries_keyboard(
            countries, page, service.users.settings(query.from_user.id).country
        ),
    )


async def countries_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    await state.clear()
    await show_countries(query, service, int(query.data.split(":")[1]))


async def country_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await state.clear()
    code = query.data.split(":")[1]
    countries = await service.countries()
    if code != "ALL" and code not in {country.code for country in countries}:
        raise ValidationError("Эта страна недоступна. Открой список стран заново.")
    views.COUNTRY_NAMES.update({country.code: country.name for country in countries})
    value = service.set_country(query.from_user.id, code)
    await query.message.edit_text(
        "✅ <b>Страна сохранена</b>\n\n" + views.settings_text(value),
        reply_markup=views.settings_keyboard(),
    )


async def limit_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await state.clear()
    value = service.set_limit(query.from_user.id, query.data.split(":")[1])
    await query.message.edit_text(
        "✅ <b>Размер рейтинга сохранён</b>\n\n" + views.settings_text(value),
        reply_markup=views.settings_keyboard(),
    )


async def city_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await state.clear()
    city = await service.provider.get(int(query.data.split(":")[1]))
    await show_city(query.message, city, service, query.from_user.id)


async def places_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await state.clear()
    city = await service.provider.get(int(query.data.split(":")[1]))
    places = await service.places(city)
    await query.message.answer(
        views.places_text(city, places),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🏙 К карточке города",
                        callback_data=f"city:{city.geoname_id}",
                    )
                ]
            ]
        ),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def near_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    city = await service.provider.get(int(query.data.split(":")[1]))
    await show_nearby(
        query.message, service, city.latitude, city.longitude, exclude=city.geoname_id
    )
    await state.clear()


async def favorite_callback(query: CallbackQuery, service: CityService) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    _, action, raw_id = query.data.split(":")
    city_id = int(raw_id)
    if action == "add":
        await service.favorite(query.from_user.id, city_id)
        city = next(
            city
            for city in service.users.favorites(query.from_user.id)
            if city.geoname_id == city_id
        )
        saved = True
    else:
        city = next(
            (
                city
                for city in service.users.favorites(query.from_user.id)
                if city.geoname_id == city_id
            ),
            None,
        )
        service.users.remove_favorite(query.from_user.id, city_id)
        saved = False
    if city is not None:
        await query.message.edit_reply_markup(
            reply_markup=views.city_keyboard(city, saved)
        )
    else:
        await query.message.answer(
            "⭐ Город уже удалён из избранного. Открой его карточку через поиск."
        )


async def favorites_callback(
    query: CallbackQuery, state: FSMContext, service: CityService
) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await state.clear()
    await show_favorites(
        query.message, service, query.from_user.id, int(query.data.split(":")[1])
    )


async def unsupported(message: Message) -> None:
    await message.answer(
        "👋 Управляй ботом с помощью кнопок. Для поиска можно "
        "просто написать название города.",
        reply_markup=views.menu(),
    )


async def error(event: ErrorEvent, state: FSMContext | None = None) -> bool:
    exc = event.exception
    if isinstance(exc, TelegramBadRequest) and "message is not modified" in exc.message:
        return True
    if isinstance(exc, CityGuideError):
        text = str(exc)
    elif isinstance(exc, sqlite3.Error):
        LOGGER.error("Ошибка хранилища: %s", type(exc).__name__)
        text = "Не получилось сохранить данные. Попробуй ещё раз чуть позже."
    else:
        LOGGER.error("Ошибка обработчика: %s", type(exc).__name__)
        text = "Не получилось выполнить действие. Попробуй ещё раз."
    message = event.update.message
    if event.update.callback_query:
        message = event.update.callback_query.message
    if isinstance(message, Message):
        try:
            keyboard = (
                views.cancel_menu()
                if state is not None and await state.get_state()
                else views.menu()
            )
            await message.answer("⚠️ " + escape(text), reply_markup=keyboard)
        except TelegramAPIError:
            LOGGER.warning("Не удалось доставить сообщение об ошибке.")
    return True


def create_router() -> Router:
    router = Router(name="cities")
    router.message.filter(F.chat.type == "private")
    router.callback_query.filter(F.message.chat.type == "private")
    router.message.register(start, CommandStart())
    router.message.register(home, F.text.in_({views.HOME, views.CANCEL}))
    for label, handler in {
        views.SEARCH: begin_search,
        views.RATING: top,
        views.FAVORITES: favorites,
        views.SETTINGS: settings,
        views.ABOUT: about,
        views.NEARBY: begin_nearby,
        views.NEAR_CITY: begin_nearby_city,
        views.COORDINATES: begin_coordinates,
    }.items():
        router.message.register(handler, F.text == label)
    router.message.register(location, F.location)
    router.message.register(unsupported, F.text.startswith("/"))
    router.message.register(coordinates, NearbyForm.coordinates, F.text)
    router.message.register(nearby_city, NearbyForm.city, F.text)
    router.message.register(search, SearchForm.query, F.text)
    router.message.register(search, F.text)
    router.message.register(unsupported)
    for pattern, handler in [
        (r"^nav:(home|search|settings|countries|limit)$", navigation_callback),
        (r"^countries:[0-9]+$", countries_callback),
        (r"^country:(ALL|[A-Z]{2})$", country_callback),
        (r"^limit:(3|5|10)$", limit_callback),
        (r"^city:[0-9]+$", city_callback),
        (r"^near:[0-9]+$", near_callback),
        (r"^places:[0-9]+$", places_callback),
        (r"^favorite:(add|del):[0-9]+$", favorite_callback),
        (r"^favorites:[0-9]+$", favorites_callback),
    ]:
        router.callback_query.register(handler, F.data.regexp(pattern))
    router.errors.register(error)
    return router
