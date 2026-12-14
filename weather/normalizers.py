"""Convert provider weather payloads into the API's internal data shape."""

from datetime import datetime, timezone

from .exceptions import ProviderBadResponse


def _to_iso_utc(timestamp: int) -> str:
    """Convert a Unix timestamp to an ISO 8601 UTC string ending in ``Z``."""
    try:
        return (
            datetime.fromtimestamp(timestamp, tz=timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
        )
    except (OverflowError, OSError) as exc:
        raise ValueError("Invalid timestamp") from exc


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
                "timezone_offset": raw["timezone"],
            },
            "observed_at": _to_iso_utc(raw["dt"]),
            "condition": {
                "code": weather_item["id"],
                "main": weather_item["main"],
                "description": weather_item["description"],
                "icon": weather_item["icon"],
            },
            "temperature": {
                "current": main["temp"],
                "feels_like": main["feels_like"],
                "min": main["temp_min"],
                "max": main["temp_max"],
            },
            "atmosphere": {
                "humidity": main["humidity"],
                "pressure": main["pressure"],
                "visibility": raw.get("visibility", None),
            },
            "wind": {
                "speed": wind.get("speed", None),
                "direction": wind.get("deg", None),
            },
            "sun": {
                "sunrise": (
                    _to_iso_utc(sys_data["sunrise"]) if "sunrise" in sys_data else None
                ),
                "sunset": (
                    _to_iso_utc(sys_data["sunset"]) if "sunset" in sys_data else None
                ),
            },
            "source": {
                "provider": "OpenWeatherMap",
                "cached": cached,
            },
        }
    except (KeyError, IndexError, TypeError, ValueError):
        raise ProviderBadResponse("Unexpected payload from weather provider") from None


def normalize_forecast(raw: dict, city, *, cached: bool = False) -> dict:
    """Normalize an OpenWeatherMap forecast response.

    Args:
        raw: Provider payload containing the forecast city and time-series list.
        city: City model used to populate the response's city details.
        cached: Whether the provider payload came from cache.

    Raises:
        ProviderBadResponse: If required fields are missing or malformed, or
            if the payload does not contain a valid timezone offset.

    Returns:
        A normalized dictionary containing city details, forecast items, and
        source metadata. Measurements remain in metric units for conversion
        when the API response is serialized.

        Each forecast item includes its UTC timestamp, conditions, temperature,
        atmosphere, wind, and precipitation. Sunrise and sunset are normalized
        once in the city's ``sun`` block.
    """
    try:
        raw_city = raw["city"]
        timezone_offset = raw_city["timezone"]

        items = []
        for entry in raw["list"]:
            weather_item = entry["weather"][0]
            main = entry["main"]
            wind = entry.get("wind", {})
            rain_mm = entry.get("rain", {}).get("3h", 0.0) or 0.0
            snow_mm = entry.get("snow", {}).get("3h", 0.0) or 0.0

            items.append(
                {
                    "timestamp": _to_iso_utc(entry["dt"]),
                    "condition": {
                        "code": weather_item["id"],
                        "main": weather_item["main"],
                        "description": weather_item["description"],
                        "icon": weather_item["icon"],
                    },
                    "temperature": {
                        "current": main["temp"],
                        "feels_like": main["feels_like"],
                        "min": main["temp_min"],
                        "max": main["temp_max"],
                    },
                    "atmosphere": {
                        "humidity": main["humidity"],
                        "pressure": main["pressure"],
                        "visibility": entry.get("visibility", None),
                        "rain_mm": round(rain_mm, 2),
                        "snow_mm": round(snow_mm, 2),
                    },
                    "wind": {
                        "speed": wind.get("speed", None),
                        "direction": wind.get("deg", None),
                    },
                    "precipitation_probability": entry.get("pop", 0.0),
                    "precipitation_mm": round(rain_mm + snow_mm, 2),
                }
            )
        return {
            "city": {
                "id": city.id,
                "name": city.name,
                "country": city.country,
                "timezone_offset": timezone_offset,
                "sun": {
                    "sunrise": (
                        _to_iso_utc(raw_city["sunrise"])
                        if "sunrise" in raw_city
                        else None
                    ),
                    "sunset": (
                        _to_iso_utc(raw_city["sunset"])
                        if "sunset" in raw_city
                        else None
                    ),
                },
            },
            "items": items,
            "source": {
                "provider": "OpenWeatherMap",
                "cached": cached,
            },
        }

    except (KeyError, IndexError, TypeError, ValueError):
        raise ProviderBadResponse(
            "Unexpected forecast payload from weather provider"
        ) from None
