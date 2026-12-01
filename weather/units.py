"""Unit systems and conversions for weather values.

The provider data is always stored and cached in metric units. Conversion
happens only when a response is built, so one cached copy serves every user.
"""


from django.db import models

MS_TO_MPH = 2.2369362920544


class UnitSystem(models.TextChoices):
    """Supported unit systems for API responses."""

    METRIC = "metric", "Metric (°C, m/s)"
    IMPERIAL = "imperial", "Imperial (°F, mph)"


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
