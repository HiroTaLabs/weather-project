"""HTTP client for retrieving weather data from OpenWeatherMap."""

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
    """Request weather data with consistent timeouts, retries, and errors.

    The client requests metric data so the application can cache one canonical
    representation and convert it for each API response. Use ``close()`` or
    the context-manager interface when managing a client directly.
    """

    DEFAULT_BASE_URL = "https://api.openweathermap.org/data/2.5"

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float | tuple[float, float] = (3.05, 5.0),
        max_retries: int = 1,
        backoff_factor: float = 0.5
    ) -> None:
        """Create a client and its retry-enabled HTTP session.

        Args:
            api_key: OpenWeatherMap API key; must not be empty.
            base_url: Provider API root, useful to override in tests.
            timeout: Connect/read timeout in seconds. A float applies the same
                timeout to both; a tuple sets them separately.
            max_retries: Maximum retry attempts for eligible server errors;
                defaults to one retry to limit upstream waiting time.
            backoff_factor: Exponential backoff factor between retry attempts.

        Raises:
            ProviderAuthError: If ``api_key`` is empty.
        """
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
        """Build a session configured to retry transient server errors.

        Args:
            max_retries: Maximum number of retry attempts.
            backoff_factor: Delay scaling factor used by urllib3 retries.

        Returns:
            A configured requests session with HTTP and HTTPS adapters.
        """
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
        """Fetch and decode a provider endpoint for the given coordinates.

        Args:
            endpoint: API endpoint path relative to the configured base URL.
            lat: Latitude of the requested location.
            lon: Longitude of the requested location.

        Returns:
            The provider's decoded JSON object.

        Raises:
            ProviderTimeout: If the request times out.
            ProviderUnavailable: For network failures or provider server errors.
            ProviderAuthError: If the API key is rejected.
            ProviderRateLimited: If the provider returns HTTP 429.
            ProviderBadResponse: For other unsuccessful or invalid responses.
        """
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
        """Return the provider's current-weather payload for coordinates.

        Args:
            lat: Latitude of the requested location.
            lon: Longitude of the requested location.

        Returns:
            The raw current-weather JSON payload in metric units.
        """
        return self._get("weather", lat=lat, lon=lon)

    def get_forecast(self, lat: float, lon: float) -> dict:
        """Return the provider's forecast payload for coordinates.

        Args:
            lat: Latitude of the requested location.
            lon: Longitude of the requested location.

        Returns:
            The raw forecast JSON payload in metric units.
        """
        return self._get("forecast", lat=lat, lon=lon)

    def close(self) -> None:
        """Close the underlying HTTP session and release its connections."""
        self.session.close()

    def __enter__(self) -> "OpenWeatherClient":
        """Return this client for use in a ``with`` statement."""
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        """Close the HTTP session when leaving a ``with`` statement."""
        self.close()


@lru_cache(maxsize=1)
def get_weather_client() -> OpenWeatherClient:
    """Return the process-wide cached OpenWeatherMap client.

    The client is initialized lazily from Django settings and reused so its
    ``requests.Session`` can keep connections alive. The one-entry cache means
    configuration changes require clearing this function's cache.

    Returns:
        The shared client configured with ``OPENWEATHER_API_KEY``.

    Raises:
        ProviderAuthError: If the configured API key is missing.
    """

    return OpenWeatherClient(api_key=settings.OPENWEATHER_API_KEY)
