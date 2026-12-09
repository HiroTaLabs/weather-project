import logging

from rest_framework import status
from rest_framework.test import APISimpleTestCase
from rest_framework.exceptions import ValidationError, NotAuthenticated, NotFound

from django.conf import settings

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

    def test_provider_message_is_never_leaked_in_response(self):
        secret_detail = "super-secret-upstream-detail-123"
        response = custom_exception_handler(ProviderAuthError(secret_detail), {})
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertNotIn(secret_detail, str(response.data))
        self.assertEqual(response.data["detail"], UpstreamServiceError.default_detail)

    def test_validation_error_with_list_or_string_does_not_crash(self):
        cases = (
            (ValidationError(["invalid item"]), ["invalid item"]),
            (ValidationError("invalid string"), ["invalid string"]),
        )
        for exc, expected_body in cases:
            with self.subTest(exc=type(exc).__name__):
                response = custom_exception_handler(exc, {})
                self.assertIsNotNone(response)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data, expected_body)
                self.assertNotIsInstance(response.data, dict)

    def test_non_provider_drf_errors_keep_status_and_add_status_code(self):
        for exc, expected_status in (
            (NotFound("missing"), status.HTTP_404_NOT_FOUND),
            (NotAuthenticated("login required"), status.HTTP_401_UNAUTHORIZED)
        ):
            with self.subTest(exc=type(exc).__name__):
                response = custom_exception_handler(exc, {})
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.data["status_code"], expected_status)

    def test_logging_levels_for_provider_errors(self):
        with self.assertLogs(
            "weather.exceptions.exception_handler",
            level="WARNING",
        ) as cm:
            custom_exception_handler(ProviderAuthError("auth fail"), {})
            custom_exception_handler(ProviderTimeout("timeout fail"), {})

        error_logs = [record for record in cm.records if record.levelno >= 40]
        warning_logs = [
            record for record in cm.records if record.levelno == logging.WARNING
        ]

        self.assertEqual(len(cm.records), 2)
        self.assertEqual(len(error_logs), 1)
        self.assertEqual(error_logs[0].levelno, logging.ERROR)
        self.assertIn("ProviderAuthError", error_logs[0].getMessage())
        self.assertEqual(len(warning_logs), 1)
        self.assertEqual(warning_logs[0].levelno, logging.WARNING)
        self.assertIn("ProviderTimeout", warning_logs[0].getMessage())

    def test_handler_configured_in_rest_framework_settings(self):
        self.assertEqual(
            settings.REST_FRAMEWORK.get("EXCEPTION_HANDLER"),
            "weather.exceptions.exception_handler.custom_exception_handler",
        )
