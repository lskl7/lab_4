import math
import re

from city_guide.domain.models import ValidationError


def parse_coordinates(value: str) -> tuple[float, float]:
    value = value.strip()
    if ";" in value:
        parts = [part.strip().replace(",", ".") for part in value.split(";")]
    else:
        parts = re.split(r"[,\s]+", value)
    try:
        if len(parts) != 2:
            raise ValueError
        latitude, longitude = map(float, parts)
    except ValueError as exc:
        raise ValidationError(
            "Не получилось прочитать координаты. Пример: 55.75, 37.61"
        ) from exc
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValidationError(
            "Широта должна быть от −90 до 90, долгота от −180 до 180."
        )
    return latitude, longitude


def distance_km(
    latitude: float, longitude: float, other_lat: float, other_lng: float
) -> float:
    lat1, lat2 = math.radians(latitude), math.radians(other_lat)
    dlat = lat2 - lat1
    dlng = math.radians(other_lng - longitude)
    value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    )
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1, max(0, value))))
