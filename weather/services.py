"""Application services that fetch and normalize weather data."""

from .client import get_weather_client
from .normalizers import normalize_current_weather, normalize_forecast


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
    raw = get_weather_client().get_current_weather(lat=city.lat, lon=city.lon)

    return normalize_current_weather(raw, city)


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
    raw = get_weather_client().get_forecast(lat=city.lat, lon=city.lon)

    return normalize_forecast(raw, city)
