from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from favorites.models import FavoriteCity, WeatherAlert
from favorites.services import (
    evaluate_temperature_alert,
    process_favorite_city_alert,
    send_weather_alert_email,
)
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

    def test_evaluate_temperature_alert_thresholds(self):
        """Map temperatures around freezing and heat thresholds to alert types."""
        self.assertEqual(evaluate_temperature_alert(-5.0), WeatherAlert.AlertType.COLD)
        self.assertEqual(evaluate_temperature_alert(0.0), WeatherAlert.AlertType.COLD)
        self.assertIsNone(evaluate_temperature_alert(15.5))
        self.assertEqual(evaluate_temperature_alert(30.0), WeatherAlert.AlertType.HEAT)
        self.assertEqual(evaluate_temperature_alert(42.0), WeatherAlert.AlertType.HEAT)

    def test_normal_temperature_creates_no_alert_or_email(self):
        """Do not create an alert or send email when temperature is in normal range."""
        alert = process_favorite_city_alert(self.fav_a, 20.0)

        self.assertIsNone(alert)
        self.assertEqual(WeatherAlert.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_verified_user_with_email_opt_in_creates_alert_and_sends_email(self):
        """Create alert with sent_email=True and send email when eligible."""
        alert = process_favorite_city_alert(self.fav_a, 35.4)

        self.assertIsNotNone(alert)
        self.assertEqual(alert.alert_type, WeatherAlert.AlertType.HEAT)
        self.assertEqual(str(alert.temperature_c), "35.4")
        self.assertTrue(alert.sent_email)
        self.assertFalse(alert.is_read)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Tehran", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["alice@example.com"])

    def test_verified_user_with_email_opt_out_creates_in_app_alert_only(self):
        """Create in-app alert without sending email when email_weather_updates=False"""
        self.user.profile.email_weather_updates = False
        self.user.profile.save(update_fields=["email_weather_updates"])

        alert = process_favorite_city_alert(self.fav_a, -2.0)

        self.assertIsNotNone(alert)
        self.assertEqual(alert.alert_type, WeatherAlert.AlertType.COLD)
        self.assertFalse(alert.sent_email)
        self.assertEqual(len(mail.outbox), 0)

    def test_unverified_user_does_not_receive_email(self):
        """Suppress alert email when user is not verified, even with opt-in enabled."""
        self.user.is_verified = False
        self.user.save(update_fields=["is_verified"])

        alert = process_favorite_city_alert(self.fav_a, 38.0)

        self.assertIsNotNone(alert)
        self.assertFalse(alert.sent_email)
        self.assertEqual(len(mail.outbox), 0)

    def test_cooldown_prevents_duplicate_alert_and_allows_other_city(self):
        """Deduplicate alerts within cooldown per favorite city, but not across cities."""  # noqa: E501
        first = process_favorite_city_alert(self.fav_a, 33.0, cooldown_hours=12)
        duplicate = process_favorite_city_alert(self.fav_a, 34.0, cooldown_hours=12)
        other_city = process_favorite_city_alert(self.fav_b, 33.0, cooldown_hours=12)

        self.assertIsNotNone(first)
        self.assertIsNone(duplicate)
        self.assertIsNotNone(other_city)
        self.assertEqual(WeatherAlert.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_alert_is_created_again_after_cooldown_expires(self):
        """Allow a new alert and email once the cooldown window has passed."""
        first = process_favorite_city_alert(self.fav_a, 33.0, cooldown_hours=12)
        expired_at = timezone.now() - timedelta(hours=13)
        WeatherAlert.objects.filter(pk=first.pk).update(created_at=expired_at)

        second = process_favorite_city_alert(self.fav_a, 36.0, cooldown_hours=12)

        self.assertIsNotNone(second)
        self.assertNotEqual(second.pk, first.pk)
        self.assertEqual(WeatherAlert.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_send_weather_alert_email_handles_smtp_failure_gracefully(self):
        """Return False and keep sent_email=False when send_mail raises."""
        with patch(
            "favorites.services.send_mail",
            side_effect=RuntimeError("SMTP down")
        ):
            result = send_weather_alert_email(
                self.user, self.city_a, WeatherAlert.AlertType.COLD, -4.0
            )
            self.assertFalse(result)

            alert = process_favorite_city_alert(self.fav_a, -4.0)
            self.assertIsNotNone(alert)
            self.assertFalse(alert.sent_email)
