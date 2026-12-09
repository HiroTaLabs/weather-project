from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from weather.client import OpenWeatherClient, get_weather_client
from weather.exceptions import (
    ProviderAuthError,
)


def _mock_response(status_code=200, json_data=None, json_side_effect=None):
    resp = MagicMock()
    resp.status_code = status_code
    if json_side_effect is not None:
        resp.json_side_effect = json_side_effect
    else:
        resp.json.return_value = json_data
    return resp


class OpenWeatherClientTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        get_weather_client.cache_clear()
        self._network_patcher = patch(
            "requests.Session.request",
            side_effect=AssertionError("Unexpected network call in test")
        )
        self._network_patcher.start()
        self.addCleanup(self._network_patcher.stop)

    def tearDown(self):
        get_weather_client.cache_clear()
        super().tearDown()

    def test_empty_api_key_raises_auth_error_and_strips_trailing_slash(self):
        with self.assertRaises(ProviderAuthError):
            OpenWeatherClient(api_key="")

        client = OpenWeatherClient(
            api_key="secret-key",
            base_url="https://example.com/api/v2///",
        )
        self.assertEqual(client.base_url, "https://example.com/api/v2")
        client.close()
