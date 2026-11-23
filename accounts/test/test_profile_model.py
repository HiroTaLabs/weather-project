from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from ..models import Profile

from locations.models import City

User = get_user_model()


class PROFILEMODEL(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="testUser",
            email="testemail@example.com",
            password="TestPassword123",
        )

        self.profile = Profile.objects.get(user=self.user)

    def test_user_has_at_most_one_profile(self):
        self.assertTrue(Profile.objects.filter(user=self.user).exists())

        with self.assertRaises(IntegrityError):
            Profile.objects.create(user=self.user)

    def test_profile_defaults(self):
        self.assertEqual(self.profile.preferred_units, Profile.TemperatureUnit.CELSIUS)
        self.assertFalse(self.profile.email_weather_updates)

    def test_only_supported_temperature_units_accepted(self):
        self.profile.preferred_units = "I"

        with self.assertRaises(ValidationError):
            self.profile.full_clean()

    def test_city_optional_and_deleting_city_clears_profile_city(self):
        city = City.objects.create(
            geoname_id=112931, name="Tehran", country="IR", lat=35.69439, lon=51.42151
        )

        self.assertIsNone(self.profile.city)

        self.profile.city = city
        self.profile.save()
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.city, city)

        city.delete()
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.city)

    def test_profile_timestamps_populated_and_updated(self):

        self.assertIsNotNone(self.profile.created_at)
        self.assertIsNotNone(self.profile.updated_at)

        initial_updated_at = self.profile.updated_at

        self.profile.email_weather_updates = True
        self.profile.save()

        later = timezone.now() + timedelta(hours=1)
        with patch("django.utils.timezone.now", return_value=later):
            self.profile.save()
        self.profile.refresh_from_db()
        self.assertGreater(self.profile.updated_at, initial_updated_at)

    def test_deleting_user_deletes_profile(self):
        profile_id = self.profile.id

        self.user.delete()

        self.assertFalse(Profile.objects.filter(id=profile_id).exists())
