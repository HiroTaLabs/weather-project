class WeatherProviderError(Exception):
    """Base class for all weather provider failures."""


class ProviderAuthError(WeatherProviderError):  # 401/403: our key is bad
    pass


class ProviderRateLimited(WeatherProviderError):  # 429
    pass


class ProviderTimeout(WeatherProviderError):  # timeout / connection error
    pass


class ProviderUnavailable(WeatherProviderError):  # 5xx
    pass


class ProviderBadResponse(WeatherProviderError):  # 400/404, bad JSON, missing fields
    pass
