class WeatherProviderError(Exception):
    """Base class for all weather provider failures.

    Catch this to handle any provider problem in one place, or catch one of
    the subclasses below to react to a specific problem.
    """


class ProviderAuthError(WeatherProviderError):
    """The provider rejected our API key (HTTP 401 or 403).

    The problem is on our side (missing, wrong, or blocked key), not the
    user's. It should be logged as an error so the developer notices.
    """


class ProviderRateLimited(WeatherProviderError):
    """The provider says we sent too many requests (HTTP 429).

    The API key is shared by all users, so this means our whole quota is used
    up, not that one user misbehaved.
    """


class ProviderTimeout(WeatherProviderError):
    """The provider did not answer in time, or could not be reached.

    Raised for request timeouts and connection errors.
    """


class ProviderUnavailable(WeatherProviderError):
    """The provider had an internal error (HTTP 5xx).

    This is usually temporary, so retrying later is reasonable.
    """


class ProviderBadResponse(WeatherProviderError):
    """The provider answered, but the answer cannot be used.

    Raised for HTTP 400 or 404 (we send coordinates from our own database, so
    these should not happen), for a body that is not valid JSON, and for
    responses that are missing fields we need.
    """
