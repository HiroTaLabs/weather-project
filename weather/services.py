from .exceptions import (
    ProviderAuthError,
)


class OpenWeatherClient:
    DEFAULT_BASE_URL = "https://api.openweathermap.org/data/2.5"

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 5.0,
        max_retries: int = 3,
        backoff_factor: float = 0.5
    ) -> None:
        if not api_key:
            raise ProviderAuthError("OpenWeather API key is missing.")

        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = self._build_session(
            max_retries=max_retries,
            backoff_factor=backoff_factor
        )
