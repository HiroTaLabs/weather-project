"""End-to-end tests for weather API flows with mocked provider HTTP responses."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from locations.models import City
from weather.client import get_weather_client

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
CURRENT_URL = "/api/weather/current/"
FORECAST_URL = "/api/weather/forecast/"


def _load_fixture(filename):
    """Load a real OpenWeatherMap response fixture from disk."""
    with (FIXTURES_DIR / filename).open("r", encoding="utf-8") as fixture_file:
        return json.load(fixture_file)


def _provider_response(payload=None, status_code=200):
    """Create a mock provider response with the requested status and JSON body."""
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = payload
    return response


@override_settings(OPENWEATHER_API_KEY="flow-test-api-key")
class WeatherFlowTests(TestCase):
    """Exercise the endpoint-to-provider-to-serializer flow without live HTTP."""

    def setUp(self):
        """Create a city and load provider fixtures used in full-stack requests."""
        super().setUp()
        cache.clear()
        get_weather_client.cache_clear()
        self.addCleanup(self._close_and_clear_weather_client)
        self.client = APIClient()
        self.city = City.objects.create(
            geoname_id=112931,
            name="Tehran DB",
            country="IR",
            lat=35.6892,
            lon=51.389,
        )
        cache.delete(f"weather:current:city:{self.city.pk}:v1")
        cache.delete(f"weather:forecast:city:{self.city.pk}:v1")
        self.current_payload = _load_fixture("current_weather.json")
        self.forecast_payload = _load_fixture("forecast.json")

    def tearDown(self):
        cache.clear()

    @staticmethod
    def _close_and_clear_weather_client():
        """Close and clear the lazily cached client after each test."""
        if get_weather_client.cache_info().currsize:
            get_weather_client().close()
        get_weather_client.cache_clear()

    def test_current_weather_full_flow_metric_and_imperial(self):
        """Return normalized current weather and requested units through the URL."""
        cases = (
            (
                "metric",
                {"current": 5.2, "feels_like": 5.2, "min": 5.2, "max": 5.2},
                0.7,
            ),
            (
                "imperial",
                {"current": 41.4, "feels_like": 41.4, "min": 41.4, "max": 41.4},
                1.7,
            ),
        )

        for system, expected_temperatures, expected_wind_speed in cases:
            with self.subTest(units=system):
                with patch(
                    "requests.Session.get",
                    return_value=_provider_response(self.current_payload),
                ) as provider_get:
                    response = self.client.get(
                        CURRENT_URL,
                        {"city": self.city.pk, "units": system},
                    )

                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(
                    set(data),
                    {
                        "city",
                        "observed_at",
                        "condition",
                        "temperature",
                        "atmosphere",
                        "wind",
                        "sun",
                        "source",
                        "units",
                    },
                )
                self.assertEqual(
                    data["city"],
                    {
                        "id": self.city.pk,
                        "name": "Tehran DB",
                        "country": "IR",
                        "timezone_offset": 12600,
                    },
                )
                self.assertEqual(data["observed_at"], "2026-12-05T09:29:53Z")
                self.assertEqual(data["condition"]["code"], 800)
                self.assertEqual(data["temperature"], expected_temperatures)
                self.assertEqual(
                    data["atmosphere"],
                    {
                        "humidity": 64,
                        "pressure": 1017,
                        "visibility": 7641,
                    },
                )
                self.assertEqual(
                    data["wind"],
                    {"speed": expected_wind_speed, "direction": 314},
                )
                self.assertEqual(
                    data["sun"],
                    {
                        "sunrise": "2026-12-05T03:29:09Z",
                        "sunset": "2026-12-05T13:21:03Z",
                    },
                )
                self.assertEqual(
                    data["source"],
                    {
                        "provider": "OpenWeatherMap",
                        "cached": system == "imperial",
                    },
                )
                self.assertEqual(
                    data["units"],
                    {
                        "system": system,
                        "temperature": "°C" if system == "metric" else "°F",
                        "wind_speed": "m/s" if system == "metric" else "mph",
                    },
                )
                if system == "metric":
                    provider_get.assert_called_once()
                    request_url = provider_get.call_args.args[0]
                    request_params = provider_get.call_args.kwargs["params"]
                    self.assertEqual(
                        request_url,
                        "https://api.openweathermap.org/data/2.5/weather",
                    )
                    self.assertEqual(
                        request_params,
                        {
                            "lat": self.city.lat,
                            "lon": self.city.lon,
                            "units": "metric",
                            "appid": "flow-test-api-key",
                        },
                    )
                else:
                    provider_get.assert_not_called()

    def test_forecast_full_flow_metric_and_imperial(self):
        """Normalize and serialize all forecast entries, including city sun data."""
        cases = (
            ("metric", 5.2, 0.8, "°C", "m/s"),
            ("imperial", 41.4, 1.7, "°F", "mph"),
        )

        for system, expected_temp, expected_wind, temp_label, wind_label in cases:
            with self.subTest(units=system):
                with patch(
                    "requests.Session.get",
                    return_value=_provider_response(self.forecast_payload),
                ) as provider_get:
                    response = self.client.get(
                        FORECAST_URL,
                        {"city": self.city.pk, "units": system},
                    )

                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(set(data), {"city", "items", "source", "units"})
                self.assertEqual(data["city"]["name"], "Tehran DB")
                self.assertEqual(data["city"]["timezone_offset"], 12600)
                self.assertEqual(
                    data["city"]["sun"],
                    {
                        "sunrise": "2026-12-05T03:29:09Z",
                        "sunset": "2026-12-05T13:21:03Z",
                    },
                )
                self.assertEqual(len(data["items"]), len(self.forecast_payload["list"]))
                self.assertEqual(data["items"][0]["timestamp"], "2026-12-05T12:00:00Z")
                self.assertEqual(
                    data["items"][0]["temperature"]["current"],
                    expected_temp,
                )
                self.assertEqual(data["items"][0]["wind"]["speed"], expected_wind)
                self.assertEqual(data["items"][0]["wind"]["direction"], 284)
                self.assertNotIn("sun", data["items"][0])
                self.assertEqual(
                    data["units"],
                    {
                        "system": system,
                        "temperature": temp_label,
                        "wind_speed": wind_label,
                    },
                )
                self.assertEqual(
                    data["source"],
                    {
                        "provider": "OpenWeatherMap",
                        "cached": system == "imperial",
                    },
                )
                if system == "metric":
                    provider_get.assert_called_once()
                    self.assertEqual(
                        provider_get.call_args.args[0],
                        "https://api.openweathermap.org/data/2.5/forecast",
                    )
                    self.assertEqual(
                        provider_get.call_args.kwargs["params"],
                        {
                            "lat": self.city.lat,
                            "lon": self.city.lon,
                            "units": "metric",
                            "appid": "flow-test-api-key",
                        },
                    )
                else:
                    provider_get.assert_not_called()

    def test_provider_failures_map_to_api_statuses(self):
        """Map provider auth, rate-limit, server, and timeout errors at the URL."""
        cases = (
            ("auth", _provider_response(status_code=401), 502),
            ("rate_limited", _provider_response(status_code=429), 503),
            ("server_error", _provider_response(status_code=500), 503),
            ("timeout", requests.Timeout("upstream timeout"), 504),
        )

        for label, provider_result, expected_status in cases:
            with self.subTest(error=label):
                with patch(
                    "requests.Session.get",
                    side_effect=(
                        provider_result
                        if isinstance(provider_result, BaseException)
                        else None
                    ),
                    return_value=(
                        None
                        if isinstance(provider_result, BaseException)
                        else provider_result
                    ),
                ):
                    response = self.client.get(
                        CURRENT_URL,
                        {"city": self.city.pk},
                    )

                self.assertEqual(response.status_code, expected_status)
                self.assertIn("detail", response.json())
                self.assertNotIn("upstream timeout", str(response.json()))
                if expected_status == 503:
                    self.assertEqual(response["Retry-After"], "60")
