"""Tests for weather request validation and response serialization."""

import copy
import json

from django.test import TestCase

from .base import NoNetworkMixin
from locations.models import City
from weather.serializers import (
    WeatherQuerySerializer,
    CurrentWeatherSerializer,
    ForecastWeatherSerializer,
)
from weather.units import UNIT_LABELS, UnitSystem


def _sample_current_payload() -> dict:
    """Return representative normalized current-weather data in metric units."""
    return {
        "city": {
            "id": 18147,
            "name": "Tehran",
            "country": "IR",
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
            "current": 5.0,
            "feels_like": 3.2,
            "min": 1.5,
            "max": 8.4,
        },
        "atmosphere": {
            "humidity": 66,
            "pressure": 1018,
            "visibility": 1953,
        },
        "wind": {
            "speed": 4.5,
            "direction": 270,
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


def _sample_forecast_payload() -> dict:
    """Return representative normalized forecast data with two entries."""
    return {
        "city": {
            "id": 18147,
            "name": "Tehran",
            "country": "IR",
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
                    "humidity": 62,
                    "pressure": 1017,
                    "visibility": 8000,
                    "rain_mm": 0.0,
                    "snow_mm": 0.0,
                },
                "wind": {
                    "speed": 2.0,
                    "direction": 120,
                },
                "precipitation_probability": 0.1,
                "precipitation_mm": 0.0,
            },
            {
                "timestamp": "2026-12-05T12:00:00Z",
                "condition": {
                    "code": 500,
                    "main": "Rain",
                    "description": "light rain",
                    "icon": "10d",
                },
                "temperature": {
                    "current": 0.0,
                    "feels_like": -1.5,
                    "min": -2.0,
                    "max": 2.5,
                },
                "atmosphere": {
                    "humidity": 80,
                    "pressure": 1015,
                    "visibility": 5000,
                    "rain_mm": 1.2,
                    "snow_mm": 0.0,
                },
                "wind": {
                    "speed": 6.0,
                    "direction": 240,
                },
                "precipitation_probability": 0.75,
                "precipitation_mm": 1.2,
            },
        ],
        "source": {
            "provider": "OpenWeatherMap",
            "cached": False,
        },
    }


class SerializerTests(NoNetworkMixin, TestCase):
    """Verify query validation and metric/imperial weather representations."""

    def setUp(self):
        """Create a city record used by the query serializer tests."""
        super().setUp()
        self.city = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )

    def test_query_serializer_valid_city_returns_instance(self):
        """Resolve a valid primary key to its City instance and retain units."""
        serializer = WeatherQuerySerializer(
            data={"city": self.city.pk, "units": "metric"}
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertIsInstance(serializer.validated_data["city"], City)
        self.assertEqual(serializer.validated_data["units"], "metric")
        self.assertEqual(serializer.validated_data["city"].pk, self.city.pk)

    def test_query_serializer_invalid_city_and_units(self):
        """Reject absent, unknown, or malformed city and unit parameters."""
        invalid_city_cases = [
            ("missing", {}),
            ("unknown", {"city": 999999}),
            ("non_numeric", {"city": "abc"}),
        ]
        for label, payload in invalid_city_cases:
            with self.subTest(case=label):
                serializer = WeatherQuerySerializer(data=payload)
                self.assertFalse(serializer.is_valid())
                self.assertIn("city", serializer.errors)

        invalid_units = WeatherQuerySerializer(
            data={"city": self.city.pk, "units": "kelvin"}
        )
        self.assertFalse(invalid_units.is_valid())
        self.assertIn("units", invalid_units.errors)

    def test_query_serializer_omitted_units_not_in_validated_data(self):
        """Leave omitted units unset so the view can use a profile preference."""
        serializer = WeatherQuerySerializer(data={"city": self.city.pk})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("units", serializer.validated_data)

    def test_current_serializer_metric_vs_imperial_and_immutability(self):
        """Keep metric values, convert imperial values, and preserve input data."""
        original = _sample_current_payload()
        snapshot = copy.deepcopy(original)

        metric_data = CurrentWeatherSerializer(
            original, context={"units": UnitSystem.METRIC}
        ).data
        self.assertEqual(original, snapshot)
        self.assertEqual(metric_data["temperature"], snapshot["temperature"])
        self.assertEqual(metric_data["wind"], snapshot["wind"])
        self.assertEqual(metric_data["atmosphere"], snapshot["atmosphere"])
        self.assertEqual(
            metric_data["units"],
            {"system": "metric", **UNIT_LABELS[UnitSystem.METRIC]},
        )

        imperial_data = CurrentWeatherSerializer(
            original, context={"units": UnitSystem.IMPERIAL}
        ).data
        self.assertEqual(original, snapshot)
        self.assertEqual(
            imperial_data["temperature"],
            {
                "current": 41.0,
                "feels_like": 37.8,
                "min": 34.7,
                "max": 47.1,
            },
        )
        self.assertEqual(imperial_data["wind"]["speed"], 10.1)
        self.assertEqual(imperial_data["wind"]["direction"], 270)
        self.assertEqual(imperial_data["atmosphere"], snapshot["atmosphere"])
        self.assertEqual(
            imperial_data["units"],
            {"system": "imperial", **UNIT_LABELS[UnitSystem.IMPERIAL]},
        )

        encoded = json.loads(json.dumps(imperial_data))
        self.assertIsInstance(encoded["units"]["system"], str)
        self.assertEqual(encoded["units"]["system"], "imperial")

    def test_current_serializer_none_wind_speed_and_none_context_units(self):
        """Keep missing wind speed as None and default missing context to metric."""
        payload = _sample_current_payload()
        payload["wind"]["speed"] = None

        data = CurrentWeatherSerializer(payload, context={"units": None}).data
        self.assertIsNone(data["wind"]["speed"])
        self.assertEqual(data["wind"]["direction"], 270)
        self.assertEqual(data["units"]["system"], "metric")

    def test_forecast_serializer_converts_each_item_and_preserves_input(self):
        """Convert every forecast measurement while preserving directions/input."""
        original = _sample_forecast_payload()
        snapshot = copy.deepcopy(original)

        data = ForecastWeatherSerializer(
            original, context={"units": UnitSystem.IMPERIAL}
        ).data
        self.assertEqual(original, snapshot)
        self.assertEqual(len(data["items"]), 2)

        first, second = data["items"]
        self.assertEqual(
            first["temperature"],
            {
                "current": 50.0,
                "feels_like": 48.2,
                "min": 46.4,
                "max": 53.6,
            },
        )
        self.assertEqual(first["wind"]["speed"], 4.5)
        self.assertEqual(first["wind"]["direction"], 120)

        self.assertEqual(
            second["temperature"],
            {
                "current": 32.0,
                "feels_like": 29.3,
                "min": 28.4,
                "max": 36.5,
            },
        )
        self.assertEqual(second["wind"]["speed"], 13.4)
        self.assertEqual(second["wind"]["direction"], 240)

        self.assertEqual(
            data["units"],
            {"system": "imperial", **UNIT_LABELS[UnitSystem.IMPERIAL]},
        )
        encoded = json.loads(json.dumps(data))
        self.assertEqual(encoded["units"]["system"], "imperial")

    def test_forecast_metric_values_are_unchanged(self):
        """Leave forecast temperatures and wind unchanged for metric requests."""
        original = _sample_forecast_payload()
        snapshot = copy.deepcopy(original)

        data = ForecastWeatherSerializer(
            original,
            context={"units": UnitSystem.METRIC},
        ).data

        self.assertEqual(data["items"], snapshot["items"])
        self.assertEqual(data["city"], snapshot["city"])
        self.assertEqual(data["source"], snapshot["source"])
        self.assertEqual(
            data["units"],
            {"system": "metric", **UNIT_LABELS[UnitSystem.METRIC]},
        )
        self.assertEqual(original, snapshot)

    def test_forecast_serializer_empty_items_keeps_units_block(self):
        """Return an empty item list while still describing the selected units."""
        empty_payload = {
            "city": _sample_forecast_payload()["city"],
            "items": [],
            "source": {"provider": "OpenWeatherMap", "cached": False},
        }
        data = ForecastWeatherSerializer(
            empty_payload, context={"units": UnitSystem.METRIC}
        ).data
        self.assertEqual(data["items"], [])
        self.assertEqual(
            data["units"],
            {"system": "metric", **UNIT_LABELS[UnitSystem.METRIC]},
        )
