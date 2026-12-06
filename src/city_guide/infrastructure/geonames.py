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


















