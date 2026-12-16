"""Application services that fetch and normalize weather data."""

import copy
from django.conf import settings
from django.core.cache import cache

from .client import get_weather_client
from .normalizers import normalize_current_weather, normalize_forecast

CURRENT_CACHE_TTL = getattr(settings, "WEATHER_CURRENT_CACHE_TTL", 1800)
FORECAST_CACHE_TTL = getattr(settings, "WEATHER_FORECAST_CACHE_TTL", 3600)


def _current_cache_key(city_id: int, version: int) -> str:
    """Build the versioned Django-cache key for a city's current weather.

    Args:
        city_id: Database ID of the city.
        version: Cache schema version, incremented when the stored shape changes.

    Returns:
        A namespaced key for the normalized metric current-weather payload.
    """
    return f"weather:current:city:{city_id}:v{version}"


def _forecast_cache_key(city_id: int, version: int) -> str:
    """Build the versioned Django-cache key for a city's forecast.

    Args:
        city_id: Database ID of the city.
        version: Cache schema version, incremented when the stored shape changes.

    Returns:
        A namespaced key for the normalized metric forecast payload.
    """
    return f"weather:forecast:city:{city_id}:v{version}"


def _with_cached_flag(payload: dict, cached: bool) -> dict:
    """Return a defensive copy marked with the cache status for this response.

    The value stored in the cache remains unchanged so cache hits can receive
    ``cached=True`` without changing the saved payload.

    Args:
        payload: Normalized weather payload.
        cached: Whether this response was served from the cache.

    Returns:
        A deep copy with ``source.cached`` set to the supplied value.
    """
    copied = copy.deepcopy(payload)
    copied.setdefault("source", {})
    copied["source"]["cached"] = cached
    return copied


def get_current_weather(city):
    """Get current weather for a city, using the cache before the provider.

    On a cache miss, fetch metric data from OpenWeatherMap, normalize it, and
    store it using the configured current-weather TTL. Cache hits bypass the
    provider. Each returned payload is a copy with an accurate ``source.cached``
    flag; cached data itself remains metric for reuse across response units.

    Args:
        city: City model with database ID and latitude/longitude coordinates.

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
    """Get a city's forecast, using the cache before the provider.

    On a cache miss, fetch metric forecast data from OpenWeatherMap, normalize
    it, and store it using the configured forecast TTL. Cache hits bypass the
    provider. Each returned payload is a copy with an accurate
    ``source.cached`` flag; cached data remains metric.

    Args:
        city: City model with database ID and latitude/longitude coordinates.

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
