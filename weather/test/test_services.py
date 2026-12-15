"""Unit tests for weather-fetching application services."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from weather import services
from weather.exceptions import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)


class WeatherServiceTests(SimpleTestCase):
    """Verify service orchestration between the client and normalizers."""

    def setUp(self):
        """Set up a coordinate-bearing city and mocked provider client."""
        self.city = SimpleNamespace(id=112931, lat=35.6892, lon=51.3890)
        self.client = Mock()
        self.client.get_current_weather.return_value = {"kind": "current-raw"}
        self.client.get_forecast.return_value = {"kind": "forecast-raw"}
        self.cache_get_patcher = patch("weather.services.cache.get", return_value=None)
        self.cache_get_patcher.start()
        self.addCleanup(self.cache_get_patcher.stop)
        self.cache_set_patcher = patch("weather.services.cache.set")
        self.cache_set_patcher.start()
        self.addCleanup(self.cache_set_patcher.stop)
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

        self.assertEqual(
            result,
            {"kind": "normalized-current", "source": {"cached": False}},
        )
        self.client_factory.assert_called_once_with()
        self.client.get_current_weather.assert_called_once_with(
            lat=self.city.lat,
            lon=self.city.lon,
        )
        normalize.assert_called_once_with({"kind": "current-raw"}, self.city)

    def test_get_forecast_fetches_and_normalizes(self):
        """Pass city coordinates and raw forecast data through the normalizer."""
        expected = {"kind": "normalized-forecast"}
        with patch(
            "weather.services.normalize_forecast",
            return_value=expected,
        ) as normalize:
            result = services.get_forecast(self.city)

        self.assertEqual(
            result,
            {"kind": "normalized-forecast", "source": {"cached": False}},
        )
        self.client_factory.assert_called_once_with()
        self.client.get_forecast.assert_called_once_with(
            lat=self.city.lat,
            lon=self.city.lon,
        )
        normalize.assert_called_once_with({"kind": "forecast-raw"}, self.city)

    def test_provider_errors_propagate_unchanged(self):
        """Preserve provider exceptions instead of wrapping or swallowing them."""
        error_types = (
            ProviderAuthError,
            ProviderBadResponse,
            ProviderRateLimited,
            ProviderTimeout,
            ProviderUnavailable,
        )

        for service_method, client_method in (
            (services.get_current_weather, self.client.get_current_weather),
            (services.get_forecast, self.client.get_forecast),
        ):
            for error_type in error_types:
                with self.subTest(
                    service=service_method.__name__,
                    error=error_type.__name__,
                ):
                    error = error_type("provider failure")
                    client_method.side_effect = error

                    with self.assertRaises(error_type) as raised:
                        service_method(self.city)

                    self.assertIs(raised.exception, error)
                    client_method.side_effect = None
