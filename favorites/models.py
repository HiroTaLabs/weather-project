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
