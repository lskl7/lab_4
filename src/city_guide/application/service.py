import re
from dataclasses import replace

from city_guide.domain.models import (
    City,
    CityDetails,
    Country,
    Place,
    Settings,
    ValidationError,
)
from city_guide.domain.ports import CityProvider, UserRepository


class CityService:
    def __init__(self, provider: CityProvider, users: UserRepository):
        self.provider = provider
        self.users = users

    async def details(self, city: City) -> CityDetails:
        return await self.provider.details(city)

    async def places(self, city: City) -> list[Place]:
        return await self.provider.places(city)

    async def countries(self) -> list[Country]:
        return await self.provider.countries()

    async def search(self, user_id: int, query: str) -> list[City]:
        query = query.strip()
        if not 2 <= len(query) <= 100:
            raise ValidationError("Название должно содержать от 2 до 100 символов.")
        return await self.provider.search(query, self.users.settings(user_id).country)

    async def nearest(self, latitude: float, longitude: float) -> list[City]:
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValidationError("Координаты выходят за допустимый диапазон.")
        return await self.provider.nearest(latitude, longitude)

    async def top(self, user_id: int) -> list[City]:
        settings = self.users.settings(user_id)
        return await self.provider.top(settings.country, settings.limit)

    def set_country(self, user_id: int, value: str) -> Settings:
        value = value.strip().upper()
        if value != "ALL" and not re.fullmatch(r"[A-Z]{2}", value):
            raise ValidationError(
                "Укажите код страны из двух букв, например RU, или ALL."
            )
        settings = replace(
            self.users.settings(user_id), country=None if value == "ALL" else value
        )
        self.users.save_settings(user_id, settings)
        return settings

    def set_limit(self, user_id: int, value: str) -> Settings:
        if value not in {"3", "5", "10"}:
            raise ValidationError("Размер рейтинга: 3, 5 или 10.")
        settings = replace(self.users.settings(user_id), limit=int(value))
        self.users.save_settings(user_id, settings)
        return settings

    async def favorite(self, user_id: int, city_id: int) -> None:
        city = await self.provider.get(city_id)
        self.users.add_favorite(user_id, city)
