from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

from .base import NoNetworkMixin

from locations.models import City

User = get_user_model()


class WeatherThrottleTests(APITestCase, NoNetworkMixin):
    def setUp(self):
        super().setUp()
        cache.clear()

        self.addCleanup(self._network_patcher.stop)
        self.addCleanup(cache.clear)

        self.city = City.objects.create(
            name="Tehran",
            country="IR",
            lat=35.6892,
            lon=51.3890,
        )
        self.user = User.objects.create_user(
            username="weather_user",
            email="weather_user@example.com",
            password="StrongPassword123!",
        )

        self.current_patcher = patch(
            "weather.views.get_current_weather",
            return_value={
                "city": {
                    "id": self.city.id,
                    "name": self.city.name,
                    "country": self.city.country,
                    "timezone_offset": 12600,
                },
                "observed_at": "2026-12-15T12:00:00Z",
                "condition": {
                    "code": 800,
                    "main": "Clear",
                    "description": "clear sky",
                    "icon": "01d",
                },
                "temperature": {
                    "current": 10.0,
                    "feels_like": 10.0,
                    "min": 8.0,
                    "max": 12.0,
                },
                "atmosphere": {
                    "humidity": 50,
                    "pressure": 1015,
                    "visibility": 10000,
                },
                "wind": {"speed": 2.0, "direction": 180},
                "sun": {
                    "sunrise": "2026-12-15T03:30:00Z",
                    "sunset": "2026-12-15T13:20:00Z",
                },
                "source": {"provider": "OpenWeatherMap", "cached": False},
            },
        )
        self.forecast_patcher = patch(
            "weather.views.get_forecast",
            return_value={
                "city": {
                    "id": self.city.id,
                    "name": self.city.name,
                    "country": self.city.country,
                    "timezone_offset": 12600,
                    "sun": {
                        "sunrise": "2026-12-15T03:30:00Z",
                        "sunset": "2026-12-15T13:20:00Z",
                    },
                },
                "items": [],
                "source": {"provider": "OpenWeatherMap", "cached": False},
            },
        )
        self.current_patcher.start()
        self.forecast_patcher.start()
        self.addCleanup(self.current_patcher.stop)
        self.addCleanup(self.forecast_patcher.stop)

    def tearDown(self):
        cache.clear()
