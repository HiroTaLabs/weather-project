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
        exc = _map_provider_error(exc)

    response = exception_handler(exc, context)
    if response is not None:
        response.data["status_code"] = response.status_code

    return response
