"""Tests for anonymous and authenticated weather-endpoint throttling."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from .base import NoNetworkMixin

from locations.models import City

User = get_user_model()


class WeatherThrottleTests(NoNetworkMixin, APITestCase):
    """Verify per-IP and per-user request limits on weather API views."""

    def setUp(self):
        """Create test records and replace provider services with fixed results."""
        super().setUp()
        cache.clear()

        self.city = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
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
        """Clear throttle state so rate counters cannot leak between tests."""
        cache.clear()

    @override_settings(
        REST_FRAMEWORK={
            "DEFAULT_AUTHENTICATION_CLASSES": [
                "rest_framework_simplejwt.authentication.JWTAuthentication",
                "rest_framework.authentication.SessionAuthentication",
            ],
            "EXCEPTION_HANDLER": (
                "weather.exceptions.exception_handler.custom_exception_handler"
            ),
            "DEFAULT_THROTTLE_RATES": {
                "weather_anon": "2/minute",
                "weather_user": "5/minute",
            },
        }
    )
    def test_anonymous_user_is_throttled_with_retry_after(self):
        """Return 429 and Retry-After after an anonymous scope exceeds its limit."""
        for url_name in ("current-weather", "forecast-weather"):
            with self.subTest(url_name=url_name):
                cache.clear()
                url = reverse(url_name)

                for _ in range(2):
                    resp = self.client.get(url, {"city": self.city.id})
                    self.assertEqual(resp.status_code, status.HTTP_200_OK)

                throttled = self.client.get(url, {"city": self.city.id})
                self.assertEqual(
                    throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS
                )
                self.assertIn("Retry-After", throttled)

    @override_settings(
        REST_FRAMEWORK={
            "DEFAULT_AUTHENTICATION_CLASSES": [
                "rest_framework_simplejwt.authentication.JWTAuthentication",
                "rest_framework.authentication.SessionAuthentication",
            ],
            "EXCEPTION_HANDLER": (
                "weather.exceptions.exception_handler.custom_exception_handler"
            ),
            "DEFAULT_THROTTLE_RATES": {
                "weather_anon": "1/minute",
                "weather_user": "3/minute",
            },
        }
    )
    def test_authenticated_user_has_separate_higher_quota(self):
        """Keep anonymous IP quota separate from an authenticated user's quota."""
        url = reverse("current-weather")

        # Exhaust anonymous quota for this IP
        first_anon = self.client.get(url, {"city": self.city.id})
        second_anon = self.client.get(url, {"city": self.city.id})
        self.assertEqual(first_anon.status_code, status.HTTP_200_OK)
        self.assertEqual(second_anon.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # Authenticated user should still succeed up to their own limit
        self.client.force_authenticate(user=self.user)
        for _ in range(3):
            resp = self.client.get(url, {"city": self.city.id})
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        fourth = self.client.get(url, {"city": self.city.id})
        self.assertEqual(fourth.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @override_settings(
        IPWARE_TRUSTED_PROXY_IPS=[],
        REST_FRAMEWORK={
            "DEFAULT_AUTHENTICATION_CLASSES": [
                "rest_framework_simplejwt.authentication.JWTAuthentication",
                "rest_framework.authentication.SessionAuthentication",
            ],
            "EXCEPTION_HANDLER": (
                "weather.exceptions.exception_handler.custom_exception_handler"
            ),
            "DEFAULT_THROTTLE_RATES": {
                "weather_anon": "1/minute",
                "weather_user": "10/minute",
            },
        },
    )
    def test_untrusted_x_forwarded_for_does_not_bypass_ip_throttle(self):
        """Ignore client-supplied forwarding headers from untrusted peers."""
        url = reverse("current-weather")

        r1 = self.client.get(
            url,
            {"city": self.city.id},
            HTTP_X_FORWARDED_FOR="198.51.100.10",
        )
        r2 = self.client.get(
            url,
            {"city": self.city.id},
            HTTP_X_FORWARDED_FOR="198.51.100.11",
        )

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
