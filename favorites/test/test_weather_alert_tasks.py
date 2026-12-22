from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings

from favorites.models import FavoriteCity, WeatherAlert
from favorites.tasks import check_favorite_city_alerts
from locations.models import City
from weather.exceptions.exceptions import WeatherProviderError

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

    def test_no_verified_favorites_returns_zero_summary(self):
        """Skip provider calls and return zeros when no verified users have favorites"""
        FavoriteCity.objects.filter(user__is_verified=True).delete()

        with patch("favorites.tasks.get_current_weather") as mocked_weather:
            result = check_favorite_city_alerts.delay().get()
            mocked_weather.assert_not_called()

        self.assertEqual(result, {"cities_checked": 0, "alerts_created": 0})
        self.assertEqual(WeatherAlert.objects.count(), 0)

    def test_deduplicates_weather_lookup_for_shared_city_and_ignores_unverified(self):
        """Fetch weather once per unique city and only evaluate verified users."""
        payload = {"temperature": {"current": 36.5}}

        with patch(
            "favorites.tasks.get_current_weather", return_value=payload
        ) as mocked_weather:
            result = check_favorite_city_alerts.delay().get()

        mocked_weather.assert_called_once_with(self.tehran)
        self.assertEqual(result["cities_checked"], 1)
        self.assertEqual(result["provider_errors"], 0)
        self.assertEqual(result["alerts_created"], 2)

        alerts_by_user = {
            alert.user_id: alert for alert in WeatherAlert.objects.order_by("id")
        }
        self.assertTrue(alerts_by_user[self.verified_user.id].sent_email)
        self.assertFalse(alerts_by_user[self.second_verified_user.id].sent_email)
        self.assertNotIn(self.unverified_user.id, alerts_by_user)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["alice@example.com"])

    def test_partial_provider_error_does_not_fail_batch(self):
        """Continue processing healthy cities when one city raises WeatherProviderError."""  # noqa: E501
        FavoriteCity.objects.create(user=self.verified_user, city=self.tabriz)

        def fake_weather(city):
            if city.pk == self.tehran.pk:
                raise WeatherProviderError("Provider timeout")
            return {"temperature": {"current": -4.0}}

        with patch("favorites.tasks.get_current_weather", side_effect=fake_weather):
            result = check_favorite_city_alerts.delay().get()

        self.assertEqual(result["cities_checked"], 1)
        self.assertEqual(result["provider_errors"], 1)
        self.assertEqual(result["alerts_created"], 1)

        alert = WeatherAlert.objects.get()
        self.assertEqual(alert.user, self.verified_user)
        self.assertEqual(alert.favorite_city.city, self.tabriz)
        self.assertEqual(alert.alert_type, WeatherAlert.AlertType.COLD)

    def test_all_provider_errors_triggers_celery_retry(self):
        """Retry the task when every city lookup fails with WeatherProviderError."""
        with (
            patch(
                "favorites.tasks.get_current_weather",
                side_effect=WeatherProviderError("Service unavailable"),
            ),
            patch.object(
                check_favorite_city_alerts,
                "retry",
                side_effect=RuntimeError("retried"),
            ) as mocked_retry,
        ):
            with self.assertRaisesMessage(RuntimeError, "retried"):
                check_favorite_city_alerts.run()

        mocked_retry.assert_called_once()
