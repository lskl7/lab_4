from dataclasses import dataclass


class CityGuideError(Exception):
    pass


class ValidationError(CityGuideError):
    pass


class ProviderError(CityGuideError):
    pass


@dataclass(frozen=True)
class City:
    geoname_id: int
    name: str
    country: str
    country_code: str
    region: str
    latitude: float
    longitude: float
    population: int | None
    timezone: str


@dataclass(frozen=True)
class Settings:
    country: str | None = None
    limit: int = 5


@dataclass(frozen=True)
class Country:
    code: str
    name: str




