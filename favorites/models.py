from django.conf import settings
from django.db import models


class FavoriteCity(models.Model):
    """Associate a user with a city saved to their favorites.

    Each user may save up to ``MAX_FAVORITES_PER_USER`` cities. A database
    constraint prevents the same city from being saved more than once by one
    user. Favorites are ordered newest first, with the primary key providing a
    stable order for entries created at the same time.
    """

    MAX_FAVORITES_PER_USER = 5

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_cities",
    )

    city = models.ForeignKey(
        "locations.City", on_delete=models.CASCADE, related_name="favorited_by"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "city"], name="unique_favorite_city_per_user"
            )
        ]
        ordering = ["-created_at", "-id"]

    def __str__(self):
        """Return a compact representation using the related object IDs."""
        return f"{self.user_id} -> {self.city_id}"


class WeatherAlert(models.Model):
    """Record a temperature alert for a user's favorite city.

    Alerts are associated with both their owner and a favorite-city record,
    store the triggering temperature in Celsius, and track email delivery and
    read status. Newest alerts appear first; the composite index supports a
    user's unread-alert queries ordered by creation time.
    """

    class AlertType(models.TextChoices):
        """Kinds of temperature events that can trigger an alert."""

        COLD = "C", "Cold"
        HEAT = "H", "Heat"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="weather_alerts",
    )
    favorite_city = models.ForeignKey(
        FavoriteCity,
        on_delete=models.CASCADE,
        related_name="alerts",
    )
    alert_type = models.CharField(
        max_length=1,
        choices=AlertType.choices,
    )
    temperature_c = models.DecimalField(max_digits=5, decimal_places=2)
    sent_email = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["user", "is_read", "-created_at"],
                name="weather_alert_user_read_idx",
            ),
        ]
