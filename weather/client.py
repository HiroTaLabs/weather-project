import requests
from functools import lru_cache
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from django.conf import settings

from .exceptions import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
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

    def _build_session(
        self,
        max_retries: int,
        backoff_factor: float
    ) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=max_retries,
            backoff_factor=backoff_factor,
            status_forcelist=(500, 502, 503, 504),
            allowed_methods=("GET", ),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def _get(self, endpoint: str, lat: float, lon: float) -> dict:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        params = {
            "lat": lat,
            "lon": lon,
            "units": "metric",
            "appid": self.api_key,
        }
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.Timeout:
            raise ProviderTimeout("Weather provider timed out.") from None
        except requests.RequestException:
            raise ProviderUnavailable(
                "Network error while contacting weather provider."
            ) from None

        if response.status_code in (401, 403):
            raise ProviderAuthError("Invalid OpenWeather API key")
        if response.status_code == 429:
            raise ProviderRateLimited("OpenWeather rate limit reached")
        if response.status_code in (400, 404):
            raise ProviderBadResponse(
                "Invalid request or location not found at provider"
            )
        if response.status_code >= 500:
            raise ProviderUnavailable("OpenWeather server error.")
        if response.status_code != 200:
            raise ProviderBadResponse(f"Unexpected status code: {response.status_code}")

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderBadResponse(
                "Invalid JSON received from weather provider."
            ) from exc

        if not isinstance(data, dict):
            raise ProviderBadResponse("Unexpected payload format from weather provider")

        return data

    def get_current_weather(self, lat: float, lon: float) -> dict:
        return self._get("weather", lat=lat, lon=lon)

    def get_forecast(self, lat: float, lon: float) -> dict:
        return self._get("forecast", lat=lat, lon=lon)

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "OpenWeatherClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


@lru_cache(maxsize=1)
def get_weather_client() -> OpenWeatherClient:
    """Return the shared OpenWeatherMap client, creating it on first use.

    The client is created once per process, so its ``requests.Session`` can
    reuse connections. Do not call this at import time.
    """

    return OpenWeatherClient(api_key=settings.OPENWEATHER_API_KEY)
