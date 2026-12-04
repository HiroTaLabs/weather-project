"""Convert provider weather payloads into the API's internal data shape."""

from datetime import datetime, timezone

from .exceptions import ProviderBadResponse


def _to_iso_utc(timestamp: int) -> str:
    """Convert a Unix timestamp to an ISO 8601 UTC string ending in ``Z``."""
    return datetime.fromtimestamp(
        timestamp,
        tz=timezone.utc
    ).isoformat().replace("+00:00", "Z")


def normalize_current_weather(raw: dict, city, *, cached: bool = False) -> dict:
    """Normalize an OpenWeatherMap current-weather response.

    Args:
        raw: Provider payload containing current conditions in metric units.
        city: City model used to populate the response's city details.
        cached: Whether the provider payload came from cache.

    Raises:
        ProviderBadResponse: If required fields are missing or malformed.

    Returns:
        A normalized dictionary with city, condition, temperature,
        atmosphere, wind, sun, timestamp, and source sections. Values remain
        in metric units; presentation-unit conversion is handled separately.
    """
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
