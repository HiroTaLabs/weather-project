"""Unit tests for the OpenWeatherMap HTTP client and its shared instance."""

from unittest.mock import MagicMock, patch

import requests

from django.test import SimpleTestCase, override_settings

from weather.client import OpenWeatherClient, get_weather_client
from weather.exceptions import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from .base import NoNetworkMixin


def _mock_response(status_code=200, json_data=None, json_side_effect=None):
    """Build a mock HTTP response with configurable status and JSON behavior.

    Args:
        status_code: HTTP status code exposed by the mock response.
        json_data: Value returned by ``response.json()`` when no error is set.
        json_side_effect: Optional exception raised by ``response.json()``.

    Returns:
        A mock response object suitable for patching the client's HTTP call.
    """
    resp = MagicMock()
    resp.status_code = status_code
    if json_side_effect is not None:
        resp.json_side_effect = json_side_effect
    else:
        resp.json.return_value = json_data
    return resp


class OpenWeatherClientTests(NoNetworkMixin, SimpleTestCase):
    """Verify provider requests, error mapping, retries, and client lifecycle.

    These tests isolate the client from the network and avoid database access.
    HTTP responses and transport failures are simulated with mocks.
    """

    def setUp(self):
        """Clear the cached client and prevent accidental real HTTP requests."""
        super().setUp()
        get_weather_client.cache_clear()

    def tearDown(self):
        """Clear the shared-client cache so settings cannot leak between tests."""
        get_weather_client.cache_clear()
        super().tearDown()

    def test_empty_api_key_raises_auth_error_and_strips_trailing_slash(self):
        """Reject an empty API key and normalize the configured base URL."""
        with self.assertRaises(ProviderAuthError):
            OpenWeatherClient(api_key="")

        client = OpenWeatherClient(
            api_key="secret-key",
            base_url="https://example.com/api/v2///",
        )
        self.addCleanup(client.close)
        self.assertEqual(client.base_url, "https://example.com/api/v2")

    def test_current_and_forecast_call_expected_endpoints_and_params(self):
        """Send both requests to their endpoint with metric coordinates and key."""
        client = OpenWeatherClient(api_key="test-key", timeout=7.5)
        self.addCleanup(client.close)
        mock_get = MagicMock(return_value=_mock_response(200, {"ok": True}))

        with patch.object(client.session, "get", mock_get):
            res_current = client.get_current_weather(lat=35.6892, lon=51.3890)
            self.assertEqual(res_current, {"ok": True})
            args, kwargs = mock_get.call_args
            self.assertEqual(args[0], f"{client.base_url}/weather")
            self.assertEqual(
                kwargs["params"],
                {
                    "lat": 35.6892,
                    "lon": 51.3890,
                    "units": "metric",
                    "appid": "test-key",
                },
            )
            self.assertEqual(kwargs["timeout"], 7.5)

            res_forecast = client.get_forecast(lat=52.2297, lon=21.0122)
            self.assertEqual(res_forecast, {"ok": True})
            args, kwargs = mock_get.call_args
            self.assertEqual(args[0], f"{client.base_url}/forecast")
            self.assertEqual(
                kwargs["params"],
                {
                    "lat": 52.2297,
                    "lon": 21.0122,
                    "units": "metric",
                    "appid": "test-key",
                },
            )
            self.assertEqual(kwargs["timeout"], 7.5)

    def test_status_code_mapping_and_no_secret_leak(self):
        """Map provider HTTP statuses to domain errors without exposing secrets."""
        secret_key = "TOP-SECRET-KEY-999"
        client = OpenWeatherClient(api_key=secret_key)
        self.addCleanup(client.close)

        cases = [
            (401, ProviderAuthError),
            (403, ProviderAuthError),
            (429, ProviderRateLimited),
            (400, ProviderBadResponse),
            (404, ProviderBadResponse),
            (500, ProviderUnavailable),
            (502, ProviderUnavailable),
            (503, ProviderUnavailable),
            (504, ProviderUnavailable),
            (418, ProviderBadResponse),
        ]

        for status_code, expected_exc in cases:
            with self.subTest(status_code=status_code):
                mock_get = MagicMock(return_value=_mock_response(status_code, {}))
                with patch.object(client.session, "get", mock_get):
                    with self.assertRaises(expected_exc) as ctx:
                        client.get_current_weather(lat=10.0, lon=20.0)
                msg = str(ctx.exception)
                self.assertNotIn(secret_key, msg)
                self.assertNotIn("api.openweathermap.org", msg)

    def test_network_exceptions_map_without_cause_or_secret(self):
        """Translate timeout and connection failures without chained secrets."""
        secret_key = "SUPER-SECRET-TOKEN"
        client = OpenWeatherClient(api_key=secret_key)
        self.addCleanup(client.close)

        for side_effect, expected_exc in (
            (requests.Timeout("timed out"), ProviderTimeout),
            (requests.ConnectionError("connection failed"), ProviderUnavailable),
        ):
            with self.subTest(expected_exc=expected_exc.__name__):
                mock_get = MagicMock(side_effect=side_effect)
                with patch.object(client.session, "get", mock_get):
                    with self.assertRaises(expected_exc) as ctx:
                        client.get_current_weather(lat=35.0, lon=51.0)
                self.assertIsNone(ctx.exception.__cause__)
                self.assertNotIn(secret_key, str(ctx.exception))
                self.assertNotIn("api.openweathermap.org", str(ctx.exception))

    def test_invalid_json_and_non_dict_json_raise_bad_response(self):
        """Reject malformed JSON and decoded payloads that are not objects."""
        client = OpenWeatherClient(api_key="test-key")
        self.addCleanup(client.close)

        for resp in (
            _mock_response(200, json_side_effect=ValueError("bad json")),
            _mock_response(200, json_data=["not", "a", "dict"]),
        ):
            with self.subTest(resp=resp):
                with patch.object(client.session, "get", return_value=resp):
                    with self.assertRaises(ProviderBadResponse):
                        client.get_current_weather(lat=35.0, lon=51.0)

    def test_session_retry_configuration(self):
        """Configure retries for transient server errors and GET requests only."""
        client = OpenWeatherClient(
            api_key="test-key",
            max_retries=4,
            backoff_factor=0.2,
        )
        self.addCleanup(client.close)
        adapter = client.session.get_adapter("https://api.openweathermap.org")
        retry = adapter.max_retries

        self.assertEqual(retry.total, 4)
        self.assertEqual(tuple(sorted(retry.status_forcelist)), (500, 502, 503, 504))
        self.assertEqual(set(retry.allowed_methods), {"GET"})

    def test_default_timeout_and_retry_limit(self):
        """Use bounded connect/read timeouts and at most one retry by default."""
        client = OpenWeatherClient(api_key="test-key")
        self.addCleanup(client.close)

        adapter = client.session.get_adapter("https://api.openweathermap.org")
        self.assertEqual(client.timeout, (3.05, 5.0))
        self.assertEqual(adapter.max_retries.total, 1)

    def test_context_manager_and_repeated_close(self):
        """Close the session on context exit and allow repeated close calls."""
        client = OpenWeatherClient(api_key="test-key")
        self.addCleanup(client.close)
        with patch.object(client.session, "close") as mock_close:
            with self.assertRaises(RuntimeError):
                with client:
                    raise RuntimeError("boom inside context")
            self.assertEqual(mock_close.call_count, 1)

            client.close()
            client.close()
            self.assertEqual(mock_close.call_count, 3)

    @override_settings(OPENWEATHER_API_KEY="cached-key")
    def test_get_weather_client_caching_and_clear(self):
        """Reuse the cached client until its one-entry cache is cleared."""
        first = get_weather_client()
        self.addCleanup(first.close)
        second = get_weather_client()
        self.assertIs(first, second)

        get_weather_client.cache_clear()
        third = get_weather_client()
        self.addCleanup(third.close)
        self.assertIsNot(first, third)

    @override_settings(OPENWEATHER_API_KEY="")
    def test_missing_api_key_in_settings_raises_auth_error_without_caching_failure(
        self,
    ):
        """Raise for missing configuration and recover when a key is supplied."""
        with self.assertRaises(ProviderAuthError):
            get_weather_client()

        with override_settings(OPENWEATHER_API_KEY="recovered-key"):
            client = get_weather_client()
            self.addCleanup(client.close)
            self.assertEqual(client.api_key, "recovered-key")
