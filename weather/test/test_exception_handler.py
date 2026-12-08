from unittest.mock import patch
from rest_framework import status
from rest_framework.test import APISimpleTestCase

from weather.exceptions.api_exceptions import (
    ServiceUnavailable,
    UpstreamServiceError,
    UpstreamTimeout,
)

from weather.exceptions.exception_handler import custom_exception_handler
from weather.exceptions import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    WeatherProviderError,
)


class _UnknownProviderError(WeatherProviderError):
    """Test-only subclass to verify fallback mapping."""


class ExceptionHandlerTests(APISimpleTestCase):
    def setUp(self):
        super().setUp()
        self._network_patcher = patch(
            "requests.Session.request",
            side_effect=AssertionError("Unexpected network call in test")
        )
        self._network_patcher.start()
        self.addCleanup(self._network_patcher.stop)

    def test_provider_errors_map_to_expected_http_statuses(self):
        cases = [
            (
                ProviderTimeout("slow"),
                status.HTTP_504_GATEWAY_TIMEOUT,
                UpstreamTimeout.default_detail
            ),
            (
                ProviderUnavailable("down"),
                status.HTTP_503_SERVICE_UNAVAILABLE,
                ServiceUnavailable.default_detail
            ),
            (
                ProviderRateLimited("too many"),
                status.HTTP_503_SERVICE_UNAVAILABLE,
                ServiceUnavailable.default_detail
            ),
            (
                ProviderAuthError("bad key"),
                status.HTTP_502_BAD_GATEWAY,
                UpstreamServiceError.default_detail
            ),
            (
                ProviderBadResponse("bad response"),
                status.HTTP_502_BAD_GATEWAY,
                UpstreamServiceError.default_detail
            ),
            (
                _UnknownProviderError("unknown"),
                status.HTTP_502_BAD_GATEWAY,
                UpstreamServiceError.default_detail
            ),
        ]

        for exc, expected_status, expected_detail in cases:
            with self.subTest(exc=type(exc).__name__):
                response = custom_exception_handler(exc, {})
                self.assertIsNotNone(response)
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.data["detail"], expected_detail)
                self.assertEqual(response.data["status_code"], expected_status)
                self.assertIn("status_code", response.data)
                self.assertIn("detail", response.data)

    def test_service_unavailable_sets_retry_after_header(self):
        for exc in (ProviderUnavailable("err"), ProviderRateLimited("limit")):
            with self.subTest(exc=type(exc).__name__):
                response = custom_exception_handler(exc, {})
                self.assertEqual(
                    response.status_code,
                    status.HTTP_503_SERVICE_UNAVAILABLE
                )
                self.assertEqual(response["Retry-After"], "60")
