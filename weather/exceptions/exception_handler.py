import logging

from rest_framework.views import exception_handler

from .api_exceptions import (
    ServiceUnavailable,
    UpstreamServiceError,
    UpstreamTimeout,
)

from .exceptions import (
    ProviderAuthError,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    WeatherProviderError,
)

logger = logging.getLogger(__name__)


def _map_provider_error(exc: WeatherProviderError):
    """Choose the API exception that matches a provider failure.

    Mapping:

    * ``ProviderTimeout`` -> 504 ``UpstreamTimeout``
    * ``ProviderUnavailable`` and ``ProviderRateLimited`` -> 503
      ``ServiceUnavailable`` (temporary, so the client may retry later)
    * everything else (``ProviderAuthError``, ``ProviderBadResponse``, and
      any provider error added later) -> 502 ``UpstreamServiceError``

    Args:
        exc: The provider failure raised by the service layer.

    Returns:
        An instance of the matching ``APIException`` subclass.
    """
    if isinstance(exc, ProviderTimeout):
        return UpstreamTimeout()

    if isinstance(exc, (ProviderUnavailable, ProviderRateLimited)):
        return ServiceUnavailable()

    return UpstreamServiceError()


def custom_exception_handler(exc, context):
    """Build the error response for an exception raised inside a view.

    Provider failures are logged and replaced by a generic API exception, so
    the client never sees provider details. Then DRF's default handler builds
    the response. For dictionary bodies a ``status_code`` field is added.
    Bodies that are not dictionaries (for example a list of validation
    messages) are left unchanged.

    Only the exception's class name and message are logged, never a traceback:
    the cause of a provider error can contain the request URL, which includes
    the API key.

    Args:
        exc: The exception raised while handling the request.
        context: Information about the view and request, supplied by DRF.

    Returns:
        A DRF ``Response``, or ``None`` for exceptions DRF does not handle
        (these become HTTP 500).
    """
    if isinstance(exc, WeatherProviderError):
        log = logger.error if isinstance(exc, ProviderAuthError) else logger.warning
        log("Weather provider failure: %s: %s", type(exc).__name__, exc)
        exc = _map_provider_error(exc)

    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict):
        response.data["status_code"] = response.status_code

    return response
