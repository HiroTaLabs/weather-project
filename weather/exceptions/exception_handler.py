import logging
from rest_framework.views import exception_handler

from .api_exceptions import (
    ServiceUnavailable,
    UpstreamServiceError,
    UpstreamTimeout,
)

from .exceptions import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    WeatherProviderError,
)

logger = logging.getLogger(__name__)


def _map_provider_error(exc: WeatherProviderError):
    if isinstance(exc, ProviderTimeout):
        return UpstreamTimeout()

    if isinstance(exc, (ProviderUnavailable, ProviderRateLimited)):
        return ServiceUnavailable()

    if isinstance(exc, (ProviderAuthError, ProviderBadResponse)):
        return UpstreamServiceError()

    return UpstreamServiceError()


def custom_exception_handler(exc, context):
    if isinstance(exc, WeatherProviderError):
        log = logger.error if isinstance(exc, ProviderAuthError) else logger.warning
        log("Weather provider failure: %s: %s", type(exc).__name__, exc)
        exc = _map_provider_error(exc)

    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict):
        response.data["status_code"] = response.status_code

    return response
