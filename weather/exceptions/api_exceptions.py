from rest_framework import status
from rest_framework.exceptions import APIException


class UpstreamServiceError(APIException):
    """The weather provider gave an answer we cannot use (HTTP 502).

    Used for a rejected API key, a bad request, or a malformed response. The
    client did nothing wrong, and retrying right away will not help.
    """

    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "The weather provider is not responding correctly."
    default_code = "upstream_error"


class UpstreamTimeout(APIException):
    """The weather provider did not answer in time (HTTP 504)."""

    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    default_detail = "The weather provider took too long to respond."
    default_code = "upstream_timeout"


class ServiceUnavailable(APIException):
    """The service cannot handle the request right now (HTTP 503).

    Used when the provider has an internal error or our request quota is used
    up. ``wait`` is the number of seconds sent to the client in the
    ``Retry-After`` header.
    """

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Service temporarily unavailable, try again later."
    default_code = "service_unavailable"
    wait = 60
