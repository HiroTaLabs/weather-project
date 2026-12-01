from datetime import datetime, timezone

from .exceptions import ProviderBadResponse


def _to_iso_utc(timestamp: int) -> str:
    return datetime.fromtimestamp(
        timestamp,
        tz=timezone.utc
    ).isoformat().replace("+00:00", "Z")


def normalize_current_weather(raw: dict, city) -> dict:
    try:
        weather_item = raw["weather"][0]
        return {
            "city": {
                "id": city.id,
                "name": city.name,
                "country": city.country,
                "timezone_offset": raw["timezone"]
                },
            "units": "metric",
            "observed_at": _to_iso_utc(raw["dt"]),
            "condition": {
                "code": weather_item["id"],
                "main": weather_item["main"],
                "description": weather_item["description"],
                "icon": weather_item["icon"]
            },
        }
    except (KeyError, IndexError, TypeError):
        raise ProviderBadResponse("Unexpected payload from weather provider") from None
