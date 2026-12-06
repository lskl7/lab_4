import asyncio
import logging
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from city_guide.domain.geo import distance_km
from city_guide.domain.models import City, CityDetails, Country, Place, ProviderError

LOGGER = logging.getLogger(__name__)


class GeoNamesClient:
    CITY_CODES = ("PPLC", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLA5", "PPL")
    BASE_URL = "https://secure.geonames.org"

    def __init__(self, username: str, client: httpx.AsyncClient):
        self.username = username
        self.client = client
        self._countries: list[Country] | None = None

    async def _request(
        self, endpoint: str, *, timeout: float = 15, attempts: int = 3, **params
    ) -> dict:
        params.update(username=self.username, lang="ru", style="FULL")
        for attempt in range(attempts):
            try:
                response = await self.client.get(
                    f"{self.BASE_URL}/{endpoint}", params=params, timeout=timeout
                )
                if response.status_code >= 500 and attempt + 1 < attempts:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Expected JSON object")
                if "status" in data:
                    status = data["status"]
                    code = status.get("value") if isinstance(status, dict) else None
                    messages = {
                        10: "GeoNames: проверьте username и активацию Web Services.",
                        11: "Город не найден.",
                        18: "Достигнут дневной лимит GeoNames. Попробуйте позднее.",
                        19: "Достигнут часовой лимит GeoNames. Попробуйте позднее.",
                        20: "Достигнут недельный лимит GeoNames.",
                    }
                    raise ProviderError(messages.get(code, "GeoNames отклонил запрос."))
                response.raise_for_status()
                return data
            except httpx.RequestError as exc:
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                raise ProviderError("GeoNames недоступен. Попробуйте позднее.") from exc
            except (httpx.HTTPStatusError, ValueError) as exc:
                raise ProviderError(
                    "Не удалось получить корректный ответ GeoNames."
                ) from exc
        raise ProviderError("Не удалось выполнить запрос GeoNames.")

    @staticmethod
    def _city(item: dict) -> City:
        try:
            timezone = item.get("timezone") or {}
            population = item.get("population")
            return City(
                geoname_id=int(item["geonameId"]),
                name=str(item.get("name") or item["toponymName"]),
                country=str(item.get("countryName", "—")),
                country_code=str(item.get("countryCode", "")),
                region=str(item.get("adminName1", "")),
                latitude=float(item["lat"]),
                longitude=float(item["lng"]),
                population=int(population) if population is not None else None,
                timezone=str(timezone.get("timeZoneId", "—")),
            )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ProviderError("GeoNames вернул неполную карточку города.") from exc

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.casefold().replace("ё", "е").split())

    def _city_items(self, data: dict) -> list[dict]:
        items = data.get("geonames")
        if not isinstance(items, list) or any(
            not isinstance(item, dict) for item in items
        ):
            raise ProviderError("Справочник вернул некорректный список городов.")
        return [item for item in items if item.get("fcode") in self.CITY_CODES]

    async def _list(self, endpoint: str, **params) -> list[City]:
        items = self._city_items(await self._request(endpoint, **params))
        return [self._city(item) for item in items]

    async def countries(self) -> list[Country]:
        if self._countries is None:
            data = await self._request("countryInfoJSON")
            items = data.get("geonames")
            if not isinstance(items, list):
                raise ProviderError("Не удалось загрузить страны. Попробуй ещё раз.")
            try:
                countries = [
                    Country(str(item["countryCode"]), str(item["countryName"]))
                    for item in items
                ]
            except (KeyError, TypeError) as exc:
                raise ProviderError("Справочник вернул неполный список стран.") from exc
            priority = {
                code: i
                for i, code in enumerate(
                    (
                        "RU",
                        "BY",
                        "KZ",
                        "AM",
                        "GE",
                        "US",
                        "DE",
                        "FR",
                        "GB",
                        "IT",
                        "ES",
                        "TR",
                    )
                )
            }
            self._countries = sorted(
                countries, key=lambda c: (priority.get(c.code, 100), c.name.casefold())
            )
        return list(self._countries)

    async def search(self, query: str, country: str | None) -> list[City]:
        params = {
            "featureClass": "P",
            "featureCode": self.CITY_CODES,
            "cities": "cities15000",
            "maxRows": 50,
            "orderby": "population",
        }
        if country:
            params["country"] = country
        wanted = self._normalize(query)
        for key in ("name_equals", "name_startsWith"):
            items = self._city_items(
                await self._request("searchJSON", **params, **{key: query})
            )
            matches = []
            for item in items:
                names = [
                    self._normalize(str(item.get(field, "")))
                    for field in ("name", "toponymName", "asciiName")
                ]
                match = (
                    wanted in names
                    if key == "name_equals"
                    else any(name.startswith(wanted) for name in names)
                )
                if match:
                    matches.append(self._city(item))
            if matches:
                return sorted(
                    {city.geoname_id: city for city in matches}.values(),
                    key=lambda c: c.population or 0,
                    reverse=True,
                )[:5]
        return []

    async def get(self, city_id: int) -> City:
        return self._city(await self._request("getJSON", geonameId=city_id))

    def _separate_cities(self, items: list[dict]) -> list[dict]:
        city_regions = {
            (item.get("countryCode"), item["adminCode1"])
            for item in items
            if item.get("fcode") in {"PPLC", "PPLA"}
            and item.get("adminCode1")
            and self._normalize(str(item.get("adminName1", "")))
            == self._normalize(str(item.get("name", "")))
        }
        return [
            item
            for item in items
            if item.get("fcode") in {"PPLC", "PPLA"}
            or (item.get("countryCode"), item.get("adminCode1")) not in city_regions
        ]

    async def nearest(self, latitude: float, longitude: float) -> list[City]:
        data = await self._request(
            "findNearbyPlaceNameJSON",
            lat=latitude,
            lng=longitude,
            radius=300,
            maxRows=100,
            cities="cities15000",
        )
        cities = [
            self._city(item) for item in self._separate_cities(self._city_items(data))
        ]
        unique = {city.geoname_id: city for city in cities}
        return sorted(
            unique.values(),
            key=lambda city: distance_km(
                latitude, longitude, city.latitude, city.longitude
            ),
        )[:5]

    async def top(self, country: str | None, limit: int) -> list[City]:
        params = {
            "featureClass": "P",
            "featureCode": self.CITY_CODES,
            "cities": "cities15000",
            "orderby": "population",
            "maxRows": limit,
        }
        if country:
            params["country"] = country
        return await self._list("searchJSON", **params)

    async def _optional_request(self, endpoint: str, **params) -> dict:
        try:
            return await self._request(endpoint, timeout=6, attempts=1, **params)
        except ProviderError:
            LOGGER.warning("Дополнительные сведения недоступны: %s", endpoint)
            return {}

    @staticmethod
    def _web_url(value: object, image: bool = False) -> str:
        if not isinstance(value, str) or not value.strip():
            return ""
        value = value.strip()
        parsed = urlsplit(value if "://" in value else "https://" + value.lstrip("/"))
        host = (parsed.hostname or "").lower()
        domains = (
            ("wikipedia.org", "wikimedia.org", "geonames.org")
            if image
            else ("wikipedia.org",)
        )
        if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
            return ""
        if not any(host == domain or host.endswith("." + domain) for domain in domains):
            return ""
        return urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, ""))

    def _articles(self, data: dict, city: City, radius: float) -> list[Place]:
        items = data.get("geonames", [])
        if not isinstance(items, list):
            return []
        result = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                lat, lng = float(item["lat"]), float(item["lng"])
                url = self._web_url(item.get("wikipediaUrl"))
                title = str(item.get("title") or "").strip()
                if (
                    not (-90 <= lat <= 90 and -180 <= lng <= 180)
                    or not url
                    or not title
                ):
                    continue
                if item.get("countryCode") and item["countryCode"] != city.country_code:
                    continue
                if distance_km(city.latitude, city.longitude, lat, lng) > radius:
                    continue
                result[url] = Place(
                    title=title[:150],
                    summary=" ".join(str(item.get("summary") or "").split())[:450],
                    url=url,
                    latitude=lat,
                    longitude=lng,
                    thumbnail=self._web_url(item.get("thumbnailImg"), image=True),
                )
            except (KeyError, ValueError, TypeError):
                continue
        return list(result.values())

    @staticmethod
    def _date_time(value: object) -> str:
        try:
            return datetime.strptime(str(value), "%Y-%m-%d %H:%M").strftime(
                "%d.%m.%Y %H:%M"
            )
        except ValueError:
            return ""

    async def details(self, city: City) -> CityDetails:
        wiki, clock = await asyncio.gather(
            self._optional_request("wikipediaSearchJSON", title=city.name, maxRows=10),
            self._optional_request(
                "timezoneJSON", lat=city.latitude, lng=city.longitude
            ),
        )
        items = wiki.get("geonames", [])
        wiki = (
            {
                "geonames": [
                    item
                    for item in items
                    if isinstance(item, dict)
                    and (
                        str(item.get("geoNameId")) == str(city.geoname_id)
                        or item.get("feature") in {"city", "adm1st", "adm2nd"}
                    )
                ]
            }
            if isinstance(items, list)
            else {}
        )
        articles = self._articles(wiki, city, radius=30)
        matches = [
            article
            for article in articles
            if self._normalize(article.title.split(" (")[0])
            == self._normalize(city.name)
        ]
        article = min(
            matches,
            key=lambda a: distance_km(
                city.latitude, city.longitude, a.latitude, a.longitude
            ),
            default=None,
        )
        local_time = self._date_time(clock.get("time"))
        if not local_time:
            try:
                local_time = datetime.now(ZoneInfo(city.timezone)).strftime(
                    "%d.%m.%Y %H:%M"
                )
            except (ZoneInfoNotFoundError, ValueError):
                pass
        return CityDetails(
            article=article,
            local_time=local_time,
            sunrise=self._date_time(clock.get("sunrise")),
            sunset=self._date_time(clock.get("sunset")),
        )

    async def places(self, city: City) -> list[Place]:
        data = await self._optional_request(
            "findNearbyWikipediaJSON",
            lat=city.latitude,
            lng=city.longitude,
            radius=5,
            maxRows=30,
        )
        if not isinstance(data.get("geonames"), list):
            data = await self._request(
                "wikipediaBoundingBoxJSON",
                timeout=8,
                attempts=1,
                north=min(90, city.latitude + 0.08),
                south=max(-90, city.latitude - 0.08),
                east=min(180, city.longitude + 0.25),
                west=max(-180, city.longitude - 0.25),
                maxRows=50,
            )
        items = data.get("geonames", [])
        if not isinstance(items, list):
            raise ProviderError(
                "Не получилось загрузить интересные места. Попробуй ещё раз."
            )
        data = {
            "geonames": [
                item
                for item in items
                if isinstance(item, dict)
                and item.get("feature")
                in {"landmark", "edu", "mountain", "waterbody", "forest", "isle"}
            ]
        }
        articles = self._articles(data, city, radius=10)
        return sorted(
            articles,
            key=lambda a: distance_km(
                city.latitude, city.longitude, a.latitude, a.longitude
            ),
        )[:5]
