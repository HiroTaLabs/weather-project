from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from accounts.models import Profile
from locations.models import City

from .base import NoNetworkMixin

User = get_user_model()


def _fake_current_normalized(city):
    return {
        "city": {
            "id": city.id,
            "name": city.name,
            "country": city.country,
            "timezone_offset": 12600,
        },
        "observed_at": "2026-12-05T08:21:13Z",
        "condition": {
            "code": 800,
            "main": "Clear",
            "description": "clear sky",
            "icon": "01d",
        },
        "temperature": {
            "current": 10.0,
            "feels_like": 9.0,
            "min": 8.0,
            "max": 12.0,
        },
        "atmosphere": {
            "humidity": 60,
            "pressure": 1018,
            "visibility": 10000,
        },
        "wind": {
            "speed": 2.0,
            "direction": 180,
        },
        "sun": {
            "sunrise": "2026-12-05T03:29:02Z",
            "sunset": "2026-12-05T13:20:55Z",
        },
        "source": {
            "provider": "OpenWeatherMap",
            "cached": False,
        },
    }


def _fake_forecast_normalized(city):
    return {
        "city": {
            "id": city.id,
            "name": city.name,
            "country": city.country,
            "timezone_offset": 12600,
            "sun": {
                "sunrise": "2026-12-05T03:29:02Z",
                "sunset": "2026-12-05T13:20:55Z",
            },
        },
        "items": [
            {
                "timestamp": "2026-12-05T09:00:00Z",
                "condition": {
                    "code": 800,
                    "main": "Clear",
                    "description": "clear sky",
                    "icon": "01d",
                },
                "temperature": {
                    "current": 10.0,
                    "feels_like": 9.0,
                    "min": 8.0,
                    "max": 12.0,
                },
                "atmosphere": {
                    "humidity": 60,
                    "pressure": 1018,
                    "visibility": 10000,
                    "rain_mm": 0.0,
                    "snow_mm": 0.0,
                },
                "wind": {
                    "speed": 2.0,
                    "direction": 180,
                },
                "precipitation_probability": 0.0,
                "precipitation_mm": 0.0,
            }
        ],
        "source": {
            "provider": "OpenWeatherMap",
            "cached": False,
        },
    }


def _service_side_effect_for(service_name, city):
    if service_name == "get_current_weather":
        return lambda _city: _fake_current_normalized(city)
    return lambda _city: _fake_forecast_normalized(city)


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
