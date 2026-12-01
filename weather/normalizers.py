from datetime import datetime, timezone

from .exceptions import ProviderBadResponse


def _to_iso_utc(timestamp: int) -> str:
    return datetime.fromtimestamp(
        timestamp,
        tz=timezone.utc
    ).isoformat().replace("+00:00", "Z")


def normalize_current_weather(raw: dict, city, *, cached: bool = False) -> dict:
    try:
        weather_item = raw["weather"][0]
        main = raw["main"]
        wind = raw.get("wind", {})
        sys_data = raw.get("sys", {})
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
            "temperature": {
                "current": main["temp"],
                "feels_like": main["feels_like"],
                "min": main["temp_min"],
                "max": main["temp_max"]
            },
            "atmosphere": {
              "humidity": main["humidity"],
              "pressure": main["pressure"],
              "visibility": raw.get("visibility", None)
            },
            "wind": {
                "speed": wind.get("speed", None),
                "direction": wind.get("deg", None)
            },
            "sun": {
                "sunrise": _to_iso_utc(
                    sys_data["sunrise"]
                ) if "sunrise" in sys_data else None,
                "sunset": _to_iso_utc(
                    sys_data["sunset"]
                ) if "sunset" in sys_data else None
            },
            "source": {
                "provider": "OpenWeatherMap",
                "cached": cached,
            }
        }
    except (KeyError, IndexError, TypeError):
        raise ProviderBadResponse("Unexpected payload from weather provider") from None
