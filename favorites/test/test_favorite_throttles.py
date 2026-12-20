from contextlib import contextmanager
from unittest.mock import patch
from copy import deepcopy

from django.conf import settings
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

THROTTLE_SETTINGS = {
    "DEFAULT_THROTTLE_RATES": {
        "favorites_write": "60/min",
        "weather_anon": "60/min",
        "weather_user": "60/min",
    }
}


class FakeClock:
    """Deterministic callable clock for testing DRF SimpleRateThrottle windows."""

    def __init__(self, start: float = 1_000_000.0):
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)


@contextmanager
def throttle_test_env(
    clock: FakeClock,
    write_rate: str = "2/min",
    weather_rate: str = "2/min"
):
    """Patch throttle timers and rates cleanly without sleeping."""

    base_rf = deepcopy(getattr(settings, "REST_FRAMEWORK", {}))
    base_rf["DEFAULT_THROTTLE_RATES"] = {
        "favorites_write": write_rate,
        "weather_anon": "60/min",
        "weather_user": weather_rate,
    }
    base_rf.setdefault(
        "EXCEPTION_HANDLER",
        "weather.exceptions.exception_handler.custom_exception_handler",
    )
    with (
        override_settings(REST_FRAMEWORK=base_rf),
        patch.object(FavoritesWriteThrottle, "timer", clock),
        patch.object(FavoritesWriteThrottle, "get_rate", return_value=write_rate),
        patch.object(WeatherUserThrottle, "timer", clock),
        patch.object(WeatherUserThrottle, "get_rate", return_value=weather_rate),
    ):
        yield


def auth_headers(user) -> dict:
    token = RefreshToken.for_user(user).access_token
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def sample_normalized_weather(city: City) -> dict:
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


@override_settings(CACHES=LOCMEM_CACHE, REST_FRAMEWORK=THROTTLE_SETTINGS)
class FavoriteThrottleTests(APITestCase):
    """Tests for ``FavoritesWriteThrottle`` and ``WeatherUserThrottle`` behavior."""

    def setUp(self):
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
            "favorite-city-detail",
            kwargs={"pk": self.fav_a.pk}
        )

    def tearDown(self):
        cache.clear()

    # ----------------------------------------------------------
    # CONFIGURATION
    # ----------------------------------------------------------

    def test_favorites_write_rate_configured_so_first_post_succeeds(self):
        self.client.credentials(**auth_headers(self.user_a))
        with throttle_test_env(self.clock, write_rate="5/min"):
            res = self.client.post(
                self.list_url, {"city": self.cities[1].id},
                format="json"
            )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_view_get_throttles_per_method(self):
        list_view = FavoriteCityListCreateView()
        detail_view = FavoriteCityDetailView()

        list_view.request = self.client.get(
            self.list_url
        ).wsgi_request
        self.assertEqual(list_view.get_throttles(), [])

        list_view.request = self.client.post(
            self.list_url,
            {}, format="json"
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
        self.client.credentials(**auth_headers(self.user_a))
        with throttle_test_env(self.clock, write_rate="2/min"):
            r1 = self.client.post(
                self.list_url,
                {"city": self.cities[1].id},
                format="json"
                )
            r2 = self.client.post(
                self.list_url,
                {"city": self.cities[2].id},
                format="json"
                )
            r3 = self.client.post(
                self.list_url,
                {"city": self.cities[3].id},
                format="json"
                )

        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r3.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Retry-After", r3)
        self.assertIn("detail", r3.data)
        self.assertEqual(r3.data.get("status_code"), 429)

    def test_failed_400_post_still_consumes_write_quota(self):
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
        self.client.credentials(**auth_headers(self.user_a))
        with throttle_test_env(self.clock, write_rate="2/min"):
            p1 = self.client.post(
                self.list_url,
                {"city": self.cities[1].id},
                format="json"
            )
            fav_1_url = reverse("favorite-city-detail", kwargs={"pk": p1.data["id"]})
            d1 = self.client.delete(fav_1_url)
            d2 = self.client.delete(self.detail_a_url)

        self.assertEqual(p1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(d1.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(d2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_write_throttle_is_per_user_and_window_resets_after_fake_clock(self):
        with throttle_test_env(self.clock, write_rate="1/min"):
            self.client.credentials(**auth_headers(self.user_a))
            r_a1 = self.client.post(
                self.list_url,
                {"city": self.cities[1].id},
                format="json"
            )
            r_a2 = self.client.post(
                self.list_url,
                {"city": self.cities[2].id},
                format="json"
            )

            self.client.credentials(**auth_headers(self.user_b))
            r_b1 = self.client.post(
                self.list_url,
                {"city": self.cities[1].id},
                format="json"
            )

            self.assertEqual(r_a1.status_code, status.HTTP_201_CREATED)
            self.assertEqual(r_a2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertEqual(r_b1.status_code, status.HTTP_201_CREATED)

            # Advance past the 60-second window
            self.clock.advance(61)
            self.client.credentials(**auth_headers(self.user_a))
            r_a3 = self.client.post(
                self.list_url,
                {"city": self.cities[3].id},
                format="json"
            )
            self.assertEqual(r_a3.status_code, status.HTTP_201_CREATED)

    def test_get_does_not_consume_write_quota_and_anonymous_401_consumes_nothing(self):
        # Anonymous POST returns 401 and does not consume quota
        res_anon = self.client.post(
            self.list_url,
            {"city": self.cities[1].id},
            format="json"
        )
        self.assertEqual(res_anon.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.credentials(**auth_headers(self.user_a))
        with (
            throttle_test_env(self.clock, write_rate="1/min"),
            patch(
                "favorites.serializers.get_current_weather",
                return_value=sample_normalized_weather(self.cities[0])
            ),
        ):
            for _ in range(3):
                self.assertEqual(
                    self.client.get(self.list_url).status_code,
                    status.HTTP_200_OK
                )
                self.assertEqual(
                    self.client.get(self.detail_a_url).status_code,
                    status.HTTP_200_OK
                )

            created = self.client.post(
                self.list_url,
                {"city": self.cities[1].id},
                format="json"
            )
            self.assertEqual(created.status_code, status.HTTP_201_CREATED)

    # ------------------------------------------------------------------
    # WEATHER QUOTA (WeatherUserThrottle used by detail GET)
    # ------------------------------------------------------------------

    def test_detail_get_weather_quota_skips_400_and_404_and_falls_back_to_null(self):
        self.client.credentials(**auth_headers(self.user_a))
        missing_url = reverse("favorite-city-detail", kwargs={"pk": 999999})
        payload = sample_normalized_weather(self.cities[0])

        with (
            throttle_test_env(self.clock, weather_rate="1/min"),
            patch(
                "favorites.serializers.get_current_weather",
                return_value=payload
            ) as mocked_weather,
        ):
            # 400 and 404 do not consume weather quota
            r_400 = self.client.get(f"{self.detail_a_url}?units=kelvin")
            r_404 = self.client.get(missing_url)
            self.assertEqual(r_400.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(r_404.status_code, status.HTTP_404_NOT_FOUND)
            mocked_weather.assert_not_called()

            # First valid GET consumes the single quota unit
            r_ok = self.client.get(self.detail_a_url)
            self.assertEqual(r_ok.status_code, status.HTTP_200_OK)
            self.assertIsNotNone(r_ok.data["current_weather"])
            self.assertEqual(mocked_weather.call_count, 1)

            # Second GET is past limit -> 200 with current_weather=None (never 429)
            r_limited = self.client.get(self.detail_a_url)
            self.assertEqual(r_limited.status_code, status.HTTP_200_OK)
            self.assertIsNone(r_limited.data["current_weather"])
            self.assertEqual(mocked_weather.call_count, 1)

            # After fake clock advances past window, weather returns again
            self.clock.advance(61)
            r_after = self.client.get(self.detail_a_url)
            self.assertEqual(r_after.status_code, status.HTTP_200_OK)
            self.assertIsNotNone(r_after.data["current_weather"])
            self.assertEqual(mocked_weather.call_count, 2)
