"""Application services that fetch and normalize weather data."""

import copy
from django.conf import settings
from django.core.cache import cache

from .client import get_weather_client
from .normalizers import normalize_current_weather, normalize_forecast

CURRENT_CACHE_TTL = getattr(settings, "WEATHER_CURRENT_CACHE_TTL", 1800)
FORECAST_CACHE_TTL = getattr(settings, "WEATHER_FORECAST_CACHE_TTL", 3600)


def _current_cache_key(city_id: int, version: int) -> str:
    return f"weather:current:city:{city_id}:v{version}"


def _forecast_cache_key(city_id: int, version: int) -> str:
    return f"weather:forecast:city:{city_id}:v{version}"


def _with_cached_flag(payload: dict, cached: bool) -> dict:
    copied = copy.deepcopy(payload)
    copied.setdefault("source", {})
    copied["source"]["cached"] = cached
    return copied


def get_current_weather(city):
    """Fetch current conditions for a city and normalize the provider data.

    Args:
        city: City model with latitude and longitude coordinates.

    Returns:
        A normalized weather dictionary in metric units.

    Raises:
        ProviderAuthError: If the provider API key is missing or rejected.
        ProviderTimeout: If the provider request times out.
        ProviderUnavailable: If the provider cannot be reached.
        ProviderRateLimited: If the provider rate limit is reached.
        ProviderBadResponse: If the provider response is invalid.
    """
    key = _current_cache_key(city.id, 1)
    cached = cache.get(key)

    if cached is not None:
        return _with_cached_flag(cached, cached=True)

    raw = get_weather_client().get_current_weather(lat=city.lat, lon=city.lon)
    normalized = normalize_current_weather(raw, city)

    cache.set(key, normalized, timeout=CURRENT_CACHE_TTL)

    return _with_cached_flag(normalized, cached=False)


def get_forecast(city):
    """Fetch forecast conditions for a city and normalize the provider data.

    Args:
        city: City model with latitude and longitude coordinates.

    Returns:
        A normalized forecast dictionary in metric units.

    Raises:
        ProviderAuthError: If the provider API key is missing or rejected.
        ProviderTimeout: If the provider request times out.
        ProviderUnavailable: If the provider cannot be reached.
        ProviderRateLimited: If the provider rate limit is reached.
        ProviderBadResponse: If the provider response is invalid.
    """
    key = _forecast_cache_key(city.id, 1)
    cached = cache.get(key)

    if cached is not None:
        return _with_cached_flag(cached, cached=True)

    raw = get_weather_client().get_forecast(lat=city.lat, lon=city.lon)
    normalized = normalize_forecast(raw, city)
    cache.set(key, normalized, timeout=FORECAST_CACHE_TTL)

    return _with_cached_flag(normalized, cached=False)
