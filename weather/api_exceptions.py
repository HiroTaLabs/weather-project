from rest_framework import status
from rest_framework.exceptions import APIException


class UpstreamServiceError(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "The weather provider is not responding correctly."
    default_code = "upstream_error"


class UpstreamTimeout(APIException):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    default_detail = "The weather provider took too long to respond."
    default_code = "upstream_timeout"


class ServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Service temporarily unavailable, try again later."
    default_code = "service_unavailable"
    wait = 60
