from django.contrib.auth import get_user_model
from django.test import TestCase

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
