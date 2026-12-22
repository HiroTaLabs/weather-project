from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from favorites.models import FavoriteCity
from locations.models import City

User = get_user_model()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    WEATHER_ALERT_FREEZING_C=0.0,
    WEATHER_ALERT_HEAT_C=30.0,
)
class WeatherAlertServicesTests(TestCase):
    """Tests for temperature evaluation, cooldown deduplication, and alert emails."""

    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword123!",
            is_verified=True,
        )
        self.user.profile.email_weather_updates = True
        self.user.profile.save(update_fields=["email_weather_updates"])

        self.city_a = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )
        self.city_b = City.objects.create(
            geoname_id=112932,
            name="Tabriz",
            country="IR",
            lat=38.08,
            lon=46.2919,
        )
        self.fav_a = FavoriteCity.objects.create(user=self.user, city=self.city_a)
        self.fav_b = FavoriteCity.objects.create(user=self.user, city=self.city_b)
