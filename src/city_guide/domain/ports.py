from typing import Protocol

from city_guide.domain.models import City, CityDetails, Country, Place, Settings


class CityProvider(Protocol):
    async def details(self, city: City) -> CityDetails: ...

    async def places(self, city: City) -> list[Place]: ...

    async def countries(self) -> list[Country]: ...

    async def search(self, query: str, country: str | None) -> list[City]: ...

    async def get(self, city_id: int) -> City: ...

    async def nearest(self, latitude: float, longitude: float) -> list[City]: ...

    async def top(self, country: str | None, limit: int) -> list[City]: ...


class UserRepository(Protocol):
    def settings(self, user_id: int) -> Settings: ...




