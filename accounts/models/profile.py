from django.conf import settings
from django.db import models


class Profile(models.Model):
    """Store optional location and weather preferences for a user."""

    class TemperatureUnit(models.TextChoices):
        """Supported temperature units for weather data."""

        CELSIUS = "C", "Celsius"
        FAHRENHEIT = "F", "Fahrenheit"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    city = models.ForeignKey(
        "locations.City",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="default_for_profiles",
    )
    email_weather_updates = models.BooleanField(default=False)
    preferred_units = models.CharField(
        max_length=1,
        choices=TemperatureUnit,
        default=TemperatureUnit.CELSIUS,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
