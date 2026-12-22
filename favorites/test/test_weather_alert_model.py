from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from favorites.models import FavoriteCity, WeatherAlert
from locations.models import City

User = get_user_model()


class WeatherAlertModelTests(TestCase):
    """Tests for the ``WeatherAlert`` model fields, ordering, and cascades."""

    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword123!",
        )
        self.other_user = User.objects.create_user(
            email="bob@example.com",
            username="bob",
            password="StrongPassword123!",
        )
        self.city = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )
        self.second_city = City.objects.create(
            geoname_id=112932,
            name="Tabriz",
            country="IR",
            lat=38.08,
            lon=46.2919,
        )
        self.favorite = FavoriteCity.objects.create(
            user=self.user,
            city=self.city,
        )
        self.second_favorite = FavoriteCity.objects.create(
            user=self.user,
            city=self.second_city,
        )
        self.alert = WeatherAlert.objects.create(
            user=self.user,
            favorite_city=self.favorite,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=30.0,
            sent_email=False,
            is_read=False,
        )

    def test_defaults_and_stored_values(self):
        """Persist alert fields and default boolean/timestamp values."""
        alert = WeatherAlert.objects.create(
            user=self.user,
            favorite_city=self.second_favorite,
            alert_type=WeatherAlert.AlertType.COLD,
            temperature_c=-2.5,
        )

        self.assertEqual(alert.user, self.user)
        self.assertEqual(alert.favorite_city, self.second_favorite)
        self.assertEqual(alert.alert_type, WeatherAlert.AlertType.COLD)
        self.assertEqual(str(alert.temperature_c), "-2.5")
        self.assertFalse(alert.sent_email)
        self.assertFalse(alert.is_read)
        self.assertIsNotNone(alert.created_at)

    def test_ordering_newest_first_and_tie_breaker_by_id(self):
        """Order alerts by descending created_at, then descending id."""
        older = WeatherAlert.objects.create(
            user=self.user,
            favorite_city=self.favorite,
            alert_type=WeatherAlert.AlertType.COLD,
            temperature_c=-1.0,
        )
        tie_1 = WeatherAlert.objects.create(
            user=self.user,
            favorite_city=self.second_favorite,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=32.0,
        )
        tie_2 = WeatherAlert.objects.create(
            user=self.user,
            favorite_city=self.second_favorite,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=35.0,
        )

        now = timezone.now()
        WeatherAlert.objects.filter(pk=older.pk).update(
            created_at=now - timedelta(hours=2)
        )
        WeatherAlert.objects.filter(pk__in=[self.alert.pk, tie_1.pk, tie_2.pk]).update(
            created_at=now
        )

        ids = list(
            WeatherAlert.objects.filter(user=self.user).values_list("id", flat=True)
        )
        self.assertEqual(ids, [tie_2.id, tie_1.id, self.alert.id, older.id])

    def test_cascade_delete_on_user_and_favorite_city(self):
        """Delete alerts when their user or favorite_city is removed."""
        other_fav = FavoriteCity.objects.create(
            user=self.other_user,
            city=self.city,
        )
        other_alert = WeatherAlert.objects.create(
            user=self.other_user,
            favorite_city=other_fav,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=31.0,
        )

        self.favorite.delete()
        self.assertFalse(WeatherAlert.objects.filter(pk=self.alert.pk).exists())
        self.assertTrue(WeatherAlert.objects.filter(pk=other_alert.pk).exists())

        self.other_user.delete()
        self.assertFalse(WeatherAlert.objects.filter(pk=other_alert.pk).exists())
