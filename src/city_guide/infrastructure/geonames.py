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
















