"""Unit tests for weather-fetching application services."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from weather import services


class WeatherServiceTests(SimpleTestCase):
    """Verify service orchestration between the client and normalizers."""

    def setUp(self):
        """Set up a coordinate-bearing city and mocked provider client."""
        self.city = SimpleNamespace(lat=35.6892, lon=51.3890)
        self.client = Mock()
        self.client.get_current_weather.return_value = {"kind": "current-raw"}
        self.client.get_forecast.return_value = {"kind": "forecast-raw"}
        self.client_factory_patcher = patch(
            "weather.services.get_weather_client",
            return_value=self.client,
        )
        self.client_factory = self.client_factory_patcher.start()
        self.addCleanup(self.client_factory_patcher.stop)

    def test_get_current_weather_fetches_and_normalizes(self):
        """Pass city coordinates and raw current data through the normalizer."""
        expected = {"kind": "normalized-current"}
        with patch(
            "weather.services.normalize_current_weather",
            return_value=expected,
        ) as normalize:
            result = services.get_current_weather(self.city)

        self.assertIs(result, expected)
        self.client_factory.assert_called_once_with()
        self.client.get_current_weather.assert_called_once_with(
            lat=self.city.lat,
            lon=self.city.lon,
        )
        normalize.assert_called_once_with({"kind": "current-raw"}, self.city)
