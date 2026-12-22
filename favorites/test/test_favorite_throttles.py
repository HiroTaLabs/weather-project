from contextlib import contextmanager
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from favorites.models import FavoriteCity
from favorites.throttles import FavoritesWriteThrottle
from favorites.views import FavoriteCityDetailView, FavoriteCityListCreateView
from locations.models import City
from weather.throttles import WeatherUserThrottle

User = get_user_model()

LOCMEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "favorites-throttles-test-cache",
    }
}


class FakeClock:
    """Deterministic callable clock for testing DRF ``SimpleRateThrottle`` windows."""

    def __init__(self, start: float = 1_000_000.0):
        """Start the clock at ``start`` seconds."""
        self.now = float(start)

    def __call__(self) -> float:
        """Return the current fake time in seconds."""
        return self.now

    def advance(self, seconds: float) -> None:
        """Move the clock forward by ``seconds``."""
        self.now += float(seconds)


@contextmanager
def throttle_test_env(
    clock: FakeClock, write_rate: str = "2/min", weather_rate: str = "2/min"
):
    """Patch throttle timers and rates so tests are fast and deterministic.

    Args:
        clock: Fake clock used by both throttles instead of ``time.time``.
        write_rate: Rate for ``FavoritesWriteThrottle``, such as ``"2/min"``.
        weather_rate: Rate for ``WeatherUserThrottle``.

    Yields:
        Nothing; the patches are active inside the ``with`` block.
    """
    with (
        patch.object(FavoritesWriteThrottle, "timer", clock),
        patch.object(FavoritesWriteThrottle, "get_rate", return_value=write_rate),
        patch.object(WeatherUserThrottle, "timer", clock),
        patch.object(WeatherUserThrottle, "get_rate", return_value=weather_rate),
    ):
        yield


def auth_headers(user) -> dict:
    """Return a Bearer ``Authorization`` header for ``user`` (a JWT access token)."""
    token = RefreshToken.for_user(user).access_token
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def sample_normalized_weather(city: City) -> dict:
    """Build a normalized current-weather dictionary (metric) for ``city``."""
    return {
        "city": {
            "id": city.id,
            "name": city.name,
            "country": city.country,
            "timezone_offset": 12600,
        },
        "observed_at": "2026-12-20T12:00:00Z",
        "condition": {
            "code": 800,
            "main": "Clear",
            "description": "clear sky",
            "icon": "01d",
        },
        "temperature": {
            "current": 20.0,
            "feels_like": 19.0,
            "min": 15.0,
            "max": 25.0,
        },
        "atmosphere": {
            "humidity": 40,
            "pressure": 1015,
            "visibility": 10000,
        },
        "wind": {"speed": 5.0, "direction": 180},
        "sun": {
            "sunrise": "2026-12-20T03:30:00Z",
            "sunset": "2026-12-20T13:30:00Z",
        },
        "source": {"provider": "OpenWeatherMap", "cached": False},
    }


@override_settings(CACHES=LOCMEM_CACHE)
class FavoriteThrottleTests(APITestCase):
    """Tests for ``FavoritesWriteThrottle`` and ``WeatherUserThrottle`` behavior."""

    def setUp(self):
        """Create two users, six cities, and one favorite for user A."""
        cache.clear()
        self.clock = FakeClock()
        self.list_url = reverse("favorite-city-list")

        self.user_a = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword123!",
        )
        self.user_b = User.objects.create_user(
            email="bob@example.com",
            username="bob",
            password="StrongPassword123!",
        )
        self.cities = [
            City.objects.create(
                geoname_id=600000 + i,
                name=f"City {i + 1}",
                country="IR",
                lat=35.0 + i * 0.1,
                lon=51.0 + i * 0.1,
            )
            for i in range(6)
        ]
        self.fav_a = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        self.detail_a_url = reverse(
            "favorite-city-detail", kwargs={"pk": self.fav_a.pk}
        )

    def tearDown(self):
        """Clear throttle history after each test."""
        cache.clear()

    # ----------------------------------------------------------
    # CONFIGURATION
    # ----------------------------------------------------------

    def test_favorites_write_rate_is_configured_in_project_settings(self):
        """Fail if the ``favorites_write`` rate is missing from the settings.

        Creating the throttle reads the rate and raises
        ``ImproperlyConfigured`` when ``DEFAULT_THROTTLE_RATES`` has no
        ``favorites_write`` entry. Nothing is patched here on purpose.
        """
        throttle = FavoritesWriteThrottle()
        self.assertGreaterEqual(throttle.num_requests, 1)

    def test_first_post_succeeds_with_project_rate(self):
        """Allow the first POST under the project's real configured rate."""
        self.client.credentials(**auth_headers(self.user_a))
        res = self.client.post(
            self.list_url, {"city": self.cities[1].id}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_view_get_throttles_per_method(self):
        """Apply the write throttle only to POST (list view) and DELETE (detail).

        Safe methods get no throttle from ``get_throttles``.
        """
        list_view = FavoriteCityListCreateView()
        detail_view = FavoriteCityDetailView()

        list_view.request = self.client.get(self.list_url).wsgi_request
        self.assertEqual(list_view.get_throttles(), [])

        list_view.request = self.client.post(
            self.list_url, {}, format="json"
        ).wsgi_request
        list_post_throttles = list_view.get_throttles()
        self.assertEqual(len(list_post_throttles), 1)
        self.assertIsInstance(list_post_throttles[0], FavoritesWriteThrottle)

        detail_view.request = self.client.get(self.detail_a_url).wsgi_request
        self.assertEqual(detail_view.get_throttles(), [])

        detail_view.request = self.client.delete(self.detail_a_url).wsgi_request
        detail_del_throttles = detail_view.get_throttles()
        self.assertEqual(len(detail_del_throttles), 1)
        self.assertIsInstance(detail_del_throttles[0], FavoritesWriteThrottle)

    # --------------------------------------------------------
    # WRITE THROTTLE (FavoritesWriteThrottle)
    # --------------------------------------------------------

    def test_post_throttled_after_limit_with_retry_after_and_project_error_shape(self):
        """Return 429 after the limit, with ``Retry-After`` and the error format.

        The error body must come from the project's exception handler, so it
        has ``detail`` and ``status_code``.
        """
        self.client.credentials(**auth_headers(self.user_a))
        with throttle_test_env(self.clock, write_rate="2/min"):
            r1 = self.client.post(
                self.list_url, {"city": self.cities[1].id}, format="json"
            )
            r2 = self.client.post(
                self.list_url, {"city": self.cities[2].id}, format="json"
            )
            r3 = self.client.post(
                self.list_url, {"city": self.cities[3].id}, format="json"
            )

        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r3.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Retry-After", r3)
        self.assertIn("detail", r3.data)
        self.assertEqual(r3.data.get("status_code"), 429)

    def test_failed_400_post_still_consumes_write_quota(self):
        """Count a rejected (400) POST toward the limit.

        Throttles run before validation, so invalid requests use up quota.
        """
        self.client.credentials(**auth_headers(self.user_a))
        with throttle_test_env(self.clock, write_rate="2/min"):
            bad_1 = self.client.post(self.list_url, {"city": 999999}, format="json")
            bad_2 = self.client.post(self.list_url, {"city": 999999}, format="json")
            ok_or_limited = self.client.post(
                self.list_url, {"city": self.cities[1].id}, format="json"
            )

        self.assertEqual(bad_1.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(bad_2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(ok_or_limited.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_post_and_delete_share_write_budget(self):
        """Use one budget for POST and DELETE (both use the same throttle scope)."""
        self.client.credentials(**auth_headers(self.user_a))
        with throttle_test_env(self.clock, write_rate="2/min"):
            p1 = self.client.post(
                self.list_url, {"city": self.cities[1].id}, format="json"
            )
            fav_1_url = reverse("favorite-city-detail", kwargs={"pk": p1.data["id"]})
            d1 = self.client.delete(fav_1_url)
            d2 = self.client.delete(self.detail_a_url)

        self.assertEqual(p1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(d1.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(d2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_write_throttle_is_per_user_and_window_resets_after_fake_clock(self):
        """Limit each user separately and allow requests again after the window."""
        with throttle_test_env(self.clock, write_rate="1/min"):
            self.client.credentials(**auth_headers(self.user_a))
            r_a1 = self.client.post(
                self.list_url, {"city": self.cities[1].id}, format="json"
            )
            r_a2 = self.client.post(
                self.list_url, {"city": self.cities[2].id}, format="json"
            )

            self.client.credentials(**auth_headers(self.user_b))
            r_b1 = self.client.post(
                self.list_url, {"city": self.cities[1].id}, format="json"
            )

            self.assertEqual(r_a1.status_code, status.HTTP_201_CREATED)
            self.assertEqual(r_a2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertEqual(r_b1.status_code, status.HTTP_201_CREATED)

            # Move past the 60-second window.
            self.clock.advance(61)
            self.client.credentials(**auth_headers(self.user_a))
            r_a3 = self.client.post(
                self.list_url, {"city": self.cities[3].id}, format="json"
            )
            self.assertEqual(r_a3.status_code, status.HTTP_201_CREATED)

    def test_get_does_not_consume_write_quota_and_anonymous_401_consumes_nothing(
        self,
    ):
        """Keep the write budget untouched by GET requests and anonymous POSTs.

        An anonymous POST gets 401 before the throttle. After several GETs on
        the list and the detail, the first POST still succeeds at 1 per minute.
        """
        res_anon = self.client.post(
            self.list_url, {"city": self.cities[1].id}, format="json"
        )
        self.assertEqual(res_anon.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.credentials(**auth_headers(self.user_a))
        with (
            throttle_test_env(self.clock, write_rate="1/min"),
            patch(
                "favorites.serializers.get_current_weather",
                return_value=sample_normalized_weather(self.cities[0]),
            ),
        ):
            for _ in range(3):
                self.assertEqual(
                    self.client.get(self.list_url).status_code, status.HTTP_200_OK
                )
                self.assertEqual(
                    self.client.get(self.detail_a_url).status_code,
                    status.HTTP_200_OK,
                )

            created = self.client.post(
                self.list_url, {"city": self.cities[1].id}, format="json"
            )
            self.assertEqual(created.status_code, status.HTTP_201_CREATED)

    # ------------------------------------------------------------------
    # WEATHER QUOTA (WeatherUserThrottle used by detail GET)
    # ------------------------------------------------------------------

    def test_detail_get_weather_quota_skips_400_and_404_and_falls_back_to_null(self):
        """Consume weather quota only for requests that reach the weather step.

        400 and 404 responses use no quota. Past the limit the view returns
        200 with ``current_weather=None`` (never 429), and weather returns after
        the fake clock passes the window.
        """
        self.client.credentials(**auth_headers(self.user_a))
        missing_url = reverse("favorite-city-detail", kwargs={"pk": 999999})
        payload = sample_normalized_weather(self.cities[0])

        with (
            throttle_test_env(self.clock, weather_rate="1/min"),
            patch(
                "favorites.serializers.get_current_weather", return_value=payload
            ) as mocked_weather,
        ):
            # 400 and 404 do not consume weather quota.
            r_400 = self.client.get(f"{self.detail_a_url}?units=kelvin")
            r_404 = self.client.get(missing_url)
            self.assertEqual(r_400.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(r_404.status_code, status.HTTP_404_NOT_FOUND)
            mocked_weather.assert_not_called()

            # The first valid GET consumes the single quota unit.
            r_ok = self.client.get(self.detail_a_url)
            self.assertEqual(r_ok.status_code, status.HTTP_200_OK)
            self.assertIsNotNone(r_ok.data["current_weather"])
            self.assertEqual(mocked_weather.call_count, 1)

            # The second GET is past the limit: 200 with no weather (never 429).
            r_limited = self.client.get(self.detail_a_url)
            self.assertEqual(r_limited.status_code, status.HTTP_200_OK)
            self.assertIsNone(r_limited.data["current_weather"])
            self.assertEqual(mocked_weather.call_count, 1)

            # After the fake clock passes the window, weather returns again.
            self.clock.advance(61)
            r_after = self.client.get(self.detail_a_url)
            self.assertEqual(r_after.status_code, status.HTTP_200_OK)
            self.assertIsNotNone(r_after.data["current_weather"])
            self.assertEqual(mocked_weather.call_count, 2)
