from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from accounts.models import Profile
from locations.models import City

from .base import NoNetworkMixin

User = get_user_model()


class WeatherViewTests(TestCase, NoNetworkMixin):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.city = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )
        self.user = User.objects.create_user(
            username="weather_user",
            email="dummyemail@gmail.com",
            password="strong-password-123",
        )
        self.profile, _ = Profile.objects.get_or_create(user=self.user)
