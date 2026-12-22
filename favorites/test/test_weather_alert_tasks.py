from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from favorites.models import FavoriteCity
from locations.models import City

User = get_user_model()


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    WEATHER_ALERT_FREEZING_C=0.0,
    WEATHER_ALERT_HEAT_C=30.0,
)
class WeatherAlertTasksTests(TestCase):
    """Tests for the periodic Celery task checking favorite-city alerts."""

    def setUp(self):
        super().setUp()
        self.verified_user = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword123!",
            is_verified=True,
        )
        self.verified_user.profile.email_weather_updates = True
        self.verified_user.profile.save(update_fields=["email_weather_updates"])

        self.second_verified_user = User.objects.create_user(
            email="bob@example.com",
            username="bob",
            password="StrongPassword123!",
            is_verified=True,
        )
        self.second_verified_user.profile.email_weather_updates = False
        self.second_verified_user.profile.save(update_fields=["email_weather_updates"])

        self.unverified_user = User.objects.create_user(
            email="carol@example.com",
            username="carol",
            password="StrongPassword123!",
            is_verified=False,
        )
        self.unverified_user.profile.email_weather_updates = True
        self.unverified_user.profile.save(update_fields=["email_weather_updates"])

        self.tehran = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )
        self.tabriz = City.objects.create(
            geoname_id=112932,
            name="Tabriz",
            country="IR",
            lat=38.08,
            lon=46.2919,
        )

        FavoriteCity.objects.create(user=self.verified_user, city=self.tehran)
        FavoriteCity.objects.create(user=self.second_verified_user, city=self.tehran)
        FavoriteCity.objects.create(user=self.unverified_user, city=self.tabriz)
