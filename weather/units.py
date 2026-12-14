"""Unit systems and conversions for weather values.

The provider data is always stored and cached in metric units. Conversion
happens only when a response is built, so one cached copy serves every user.
"""


from django.db import models

# Exact conversion factor used to convert meters per second to miles per hour.
MS_TO_MPH = 2.2369362920544


class UnitSystem(models.TextChoices):
    """Supported unit systems for API responses."""

    METRIC = "metric", "Metric (°C, m/s)"
    IMPERIAL = "imperial", "Imperial (°F, mph)"


# Display labels included in API responses for each supported unit system.
UNIT_LABELS = {
    UnitSystem.METRIC: {
        "temperature": "°C",
        "wind_speed": "m/s",
    },
    UnitSystem.IMPERIAL: {
        "temperature": "°F",
        "wind_speed": "mph",
    },
}


def celsius_to_fahrenheit(celsius: float) -> float:
    """Convert a temperature from degrees Celsius to degrees Fahrenheit."""
    return celsius * 9 / 5 + 32


def ms_to_mph(meters_per_second: float) -> float:
    """Convert a speed from meters per second to miles per hour."""
    return meters_per_second * MS_TO_MPH


def convert_temperature(celsius, system):
    """Convert Celsius to the requested system, preserving ``None`` values.

    Args:
        celsius: Temperature in degrees Celsius, or ``None`` if unavailable.
        system: A ``UnitSystem`` value specifying the response system.

    Returns:
        The temperature in Celsius for metric, Fahrenheit for imperial, or
        ``None`` when the input is unavailable.
    """
    if celsius is None or system != UnitSystem.IMPERIAL:
        return celsius
    return celsius_to_fahrenheit(celsius)


def convert_wind_speed(meters_per_second, system):
    """Convert meters per second to the requested system, preserving ``None``.

    Args:
        meters_per_second: Wind speed in m/s, or ``None`` if unavailable.
        system: A ``UnitSystem`` value specifying the response system.

    Returns:
        Wind speed in m/s for metric, mph for imperial, or ``None`` when the
        input is unavailable.
    """
    if meters_per_second is None or system != UnitSystem.IMPERIAL:
        return meters_per_second
    return ms_to_mph(meters_per_second)
