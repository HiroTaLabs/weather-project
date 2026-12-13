from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import resolve, reverse

from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import Profile
from locations.models import City
from weather.exceptions import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    ServiceUnavailable,
    UpstreamServiceError,
    UpstreamTimeout,
)

from .base import NoNetworkMixin
from weather.views import CurrentWeatherView, ForecastWeatherView

User = get_user_model()

ENDPOINTS = (
    (
        "current-weather",
        "/api/weather/current/",
        CurrentWeatherView,
        "get_current_weather"
    ),
    (
        "forecast-weather",
        "/api/weather/forecast/",
        ForecastWeatherView,
        "get_forecast"
    ),
)


def _fake_current_normalized(city):
    """Return normalized current-weather data for a city endpoint test."""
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
    """Return normalized forecast data for a city endpoint test."""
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
    """Build the mocked service result associated with a weather endpoint."""
    if service_name == "get_current_weather":
        return lambda _city: _fake_current_normalized(city)
    return lambda _city: _fake_forecast_normalized(city)


class WeatherViewTests(NoNetworkMixin, TestCase):
    """Verify URL behavior, validation, unit preferences, and error responses."""

    def setUp(self):
        """Create a city, user, profile, and API client for each test."""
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

    def test_url_names_reverse_and_resolve(self):
        """Ensure public URL names point to the expected view classes."""
        for url_name, expected_path, view_cls, _ in ENDPOINTS:
            with self.subTest(url_name=url_name):
                reverse_url = reverse(url_name)
                self.assertEqual(reverse_url, expected_path)
                match = resolve(expected_path)
                self.assertIs(match.func.view_class, view_cls)

    def test_anonymous_200_and_expected_top_level_keys(self):
        """Return the expected response shape to anonymous clients."""
        for url_name, _, _, service_name in ENDPOINTS:
            with self.subTest(url_name=url_name):
                with patch(
                    f"weather.views.{service_name}",
                    side_effect=_service_side_effect_for(service_name, self.city),
                ) as mock_service:
                    resp = self.client.get(reverse(url_name), {"city": self.city.pk})

                self.assertEqual(resp.status_code, status.HTTP_200_OK)
                mock_service.assert_called_once_with(self.city)
                expected_keys = (
                    {
                        "city",
                        "observed_at",
                        "condition",
                        "temperature",
                        "atmosphere",
                        "wind",
                        "sun",
                        "source",
                        "units"
                    }
                    if service_name == "get_current_weather"
                    else {"city", "items", "source", "units"}
                )
                self.assertEqual(set(resp.data.keys()), expected_keys)

    def test_400_validation_errors_do_not_call_service(self):
        """Reject invalid query parameters before invoking the weather service."""
        bad_queries = [
            ("missing_city", {}, "city"),
            ("unknown_city", {"city": 999999}, "city"),
            ("non_numeric_city", {"city": "invalid"}, "city"),
            ("invalid_units", {"city": self.city.pk, "units": "rankine"}, "units"),
        ]

        for url_name, _, _, service_name in ENDPOINTS:
            for case_label, params, err_field in bad_queries:
                with self.subTest(url_name=url_name, case=case_label):
                    with patch(f"weather.views.{service_name}") as mock_service:
                        resp = self.client.get(reverse(url_name), params)

                    self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                    self.assertIn(err_field, resp.data)
                    mock_service.assert_not_called()

    def _extract_temperature_c(self, payload, service_name):
        """Read the first temperature from either current or forecast output."""
        if service_name == "get_current_weather":
            return payload["temperature"]["current"]
        return payload["items"][0]["temperature"]["current"]

    def test_unit_priority_rules(self):
        """Apply explicit units first, then profile preference, then metric."""
        for url_name, _, _, service_name in ENDPOINTS:
            with self.subTest(url_name=url_name):
                with patch(
                    f"weather.views.{service_name}",
                    side_effect=_service_side_effect_for(service_name, self.city),
                ):
                    # 1. Anonymous default -> metric (10.0)
                    r1 = self.client.get(reverse(url_name), {"city": self.city.pk})
                    self.assertEqual(r1.data["units"]["system"], "metric")
                    self.assertEqual(self._extract_temperature_c(
                        r1.data,
                        service_name
                    ), 10.0)

                    # 2. Explicit units=imperial -> imperial (50.0)
                    r2 = self.client.get(
                        reverse(url_name), {"city": self.city.pk, "units": "imperial"}
                    )
                    self.assertEqual(r2.data["units"]["system"], "imperial")
                    self.assertEqual(self._extract_temperature_c(
                        r2.data,
                        service_name
                    ), 50.0)

                    # 3. Profile F without units -> imperial (50.0)
                    self.client.force_authenticate(user=self.user)
                    self.profile.preferred_units = Profile.TemperatureUnit.FAHRENHEIT
                    self.profile.save(update_fields=["preferred_units"])
                    self.user.refresh_from_db()

                    r3 = self.client.get(reverse(url_name), {"city": self.city.pk})
                    self.assertEqual(r3.data["units"]["system"], "imperial")
                    self.assertEqual(self._extract_temperature_c(
                        r3.data,
                        service_name
                    ), 50.0)

                    # 4. Profile F with explicit units=metric -> metric (10.0)
                    r4 = self.client.get(
                        reverse(url_name), {"city": self.city.pk, "units": "metric"}
                    )
                    self.assertEqual(r4.data["units"]["system"], "metric")
                    self.assertEqual(self._extract_temperature_c(
                        r4.data,
                        service_name
                    ), 10.0)

                    # 5. Profile C without units -> metric (10.0)
                    self.profile.preferred_units = Profile.TemperatureUnit.CELSIUS
                    self.profile.save(update_fields=["preferred_units"])
                    self.user.refresh_from_db()

                    r5 = self.client.get(reverse(url_name), {"city": self.city.pk})
                    self.assertEqual(r5.data["units"]["system"], "metric")
                    self.assertEqual(self._extract_temperature_c(
                        r5.data,
                        service_name
                    ), 10.0)

                    self.client.force_authenticate(user=None)

    def test_jwt_bearer_token_authentication_if_configured(self):
        """Honor a Fahrenheit profile preference for authenticated JWT users."""
        try:
            from rest_framework_simplejwt.tokens import AccessToken
        except ImportError:
            self.skipTest("djangorestframework-simplejwt is not installed")

        token = str(AccessToken.for_user(self.user))
        self.profile.preferred_units = Profile.TemperatureUnit.FAHRENHEIT
        self.profile.save(update_fields=["preferred_units"])

        for url_name, _, _, service_name in ENDPOINTS:
            with self.subTest(url_name=url_name):
                with patch(
                    f"weather.views.{service_name}",
                    side_effect=_service_side_effect_for(service_name, self.city),
                ):
                    resp = self.client.get(
                        reverse(url_name),
                        {"city": self.city.pk},
                        HTTP_AUTHORIZATION=f"Bearer {token}",
                    )
                self.assertEqual(resp.status_code, status.HTTP_200_OK)
                self.assertEqual(resp.data["units"]["system"], "imperial")

    def test_disallowed_http_methods_return_405(self):
        """Reject write methods on read-only current and forecast endpoints."""
        for url_name, _, _, _ in ENDPOINTS:
            url = reverse(url_name)
            for method_name in ("post", "put", "patch", "delete"):
                with self.subTest(url_name=url_name, method=method_name):
                    resp = getattr(self.client, method_name)(
                        url,
                        {"city": self.city.pk}
                    )
                    self.assertEqual(
                        resp.status_code,
                        status.HTTP_405_METHOD_NOT_ALLOWED
                    )

    def test_provider_errors_map_through_real_url_without_leaking_secrets(self):
        """Map provider failures at the HTTP boundary without exposing details."""
        secret_msg = "TOP-SECRET-PROVIDER-ERROR-987"
        error_cases = [
            (
                ProviderTimeout(secret_msg),
                status.HTTP_504_GATEWAY_TIMEOUT,
                UpstreamTimeout.default_detail, None
            ),
            (
                ProviderUnavailable(secret_msg),
                status.HTTP_503_SERVICE_UNAVAILABLE,
                ServiceUnavailable.default_detail,
                "60"
            ),
            (
                ProviderRateLimited(secret_msg),
                status.HTTP_503_SERVICE_UNAVAILABLE,
                ServiceUnavailable.default_detail,
                "60"
            ),
            (
                ProviderAuthError(secret_msg),
                status.HTTP_502_BAD_GATEWAY,
                UpstreamServiceError.default_detail,
                None
            ),
            (
                ProviderBadResponse(secret_msg),
                status.HTTP_502_BAD_GATEWAY,
                UpstreamServiceError.default_detail,
                None
            ),
        ]

        for url_name, _, _, service_name in ENDPOINTS:
            for exc, expected_status, expected_detail, retry_after in error_cases:
                with self.subTest(url_name=url_name, exc=type(exc).__name__):
                    with patch(f"weather.views.{service_name}", side_effect=exc):
                        resp = self.client.get(
                            reverse(url_name),
                            {"city": self.city.pk}
                        )

                    self.assertEqual(resp.status_code, expected_status)
                    self.assertEqual(resp.data["detail"], expected_detail)
                    self.assertEqual(resp.data["status_code"], expected_status)
                    self.assertNotIn(secret_msg, str(resp.content))
                    if retry_after is not None:
                        self.assertEqual(resp["Retry-After"], retry_after)

    def test_query_counts_for_anonymous_and_authenticated_users(self):
        """Guard query counts for anonymous and real JWT-authenticated requests."""
        try:
            from rest_framework_simplejwt.tokens import AccessToken
        except ImportError:
            self.skipTest("djangorestframework-simplejwt is not installed")

        token = str(AccessToken.for_user(self.user))
        for url_name, _, _, service_name in ENDPOINTS:
            with self.subTest(url_name=url_name):
                with patch(
                    f"weather.views.{service_name}",
                    side_effect=_service_side_effect_for(service_name, self.city),
                ):
                    self.client.force_authenticate(user=None)
                    with self.assertNumQueries(1):
                        resp_anon = self.client.get(
                            reverse(url_name),
                            {"city": self.city.pk}
                        )
                    self.assertEqual(resp_anon.status_code, status.HTTP_200_OK)

                    self.client.credentials(
                        HTTP_AUTHORIZATION=f"Bearer {token}"
                    )
                    with self.assertNumQueries(3):
                        resp_auth = self.client.get(
                            reverse(url_name),
                            {"city": self.city.pk}
                        )
                    self.assertEqual(resp_auth.status_code, status.HTTP_200_OK)
                    self.client.credentials()
