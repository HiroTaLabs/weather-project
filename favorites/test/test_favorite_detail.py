from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Profile
from favorites.models import FavoriteCity
from favorites.throttles import FavoritesWriteThrottle
from locations.models import City
from weather.exceptions import (
    ProviderAuthError,
    ProviderBadResponse,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    WeatherProviderError,
)
from weather.throttles import WeatherUserThrottle

User = get_user_model()

LOCMEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "favorites-detail-test-cache",
    }
}


def weather_user_rate(rate: str):
    """Return a patcher that sets the per-user weather throttle rate.

    Works as a decorator or as a context manager and does not add an argument
    to the decorated test.
    """
    return patch.object(WeatherUserThrottle, "get_rate", new=lambda self: rate)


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


def auth_headers(user) -> dict:
    """Return a Bearer ``Authorization`` header for ``user`` (a JWT access token)."""
    token = RefreshToken.for_user(user).access_token
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@override_settings(CACHES=LOCMEM_CACHE)
class FavoriteDetailAPITests(APITestCase):
    """Tests for ``GET`` and ``DELETE`` on ``favorite-city-detail``."""

    def setUp(self):
        """Create two users with one favorite each, and relax the throttles.

        Both throttles are raised to a very high rate by default, so tests are
        not limited by them. Tests about the weather quota lower the weather
        rate themselves.
        """
        cache.clear()
        for throttle_class in (FavoritesWriteThrottle, WeatherUserThrottle):
            patcher = patch.object(
                throttle_class, "get_rate", new=lambda self: "1000/min"
            )
            patcher.start()
            self.addCleanup(patcher.stop)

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
        self.city_a = City.objects.create(
            geoname_id=400001,
            name="Tehran",
            country="IR",
            lat=35.6892,
            lon=51.3890,
        )
        self.city_b = City.objects.create(
            geoname_id=400002,
            name="Berlin",
            country="DE",
            lat=52.5200,
            lon=13.4050,
        )
        self.fav_a = FavoriteCity.objects.create(user=self.user_a, city=self.city_a)
        self.fav_b = FavoriteCity.objects.create(user=self.user_b, city=self.city_b)

        # Ensure profiles exist if signals do not create them automatically.
        Profile.objects.get_or_create(user=self.user_a)
        Profile.objects.get_or_create(user=self.user_b)

        self.url_a = reverse("favorite-city-detail", kwargs={"pk": self.fav_a.pk})
        self.url_b = reverse("favorite-city-detail", kwargs={"pk": self.fav_b.pk})
        self.url_missing = reverse("favorite-city-detail", kwargs={"pk": 999999})

    def tearDown(self):
        """Clear throttle and cache state after each test."""
        cache.clear()

    # ------------------------------------------------------------------
    # AUTHENTICATION AND ACCESS POLICY (401 vs 404, never 403)
    # ------------------------------------------------------------------

    def test_anonymous_get_and_delete_return_401_even_for_missing_id(self):
        """Return 401 to anonymous users before looking up the record.

        A missing ID must not reveal anything to an anonymous user, and the
        weather service must not be called.
        """
        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            for url in (self.url_a, self.url_missing):
                for method in ("get", "delete"):
                    with self.subTest(url=url, method=method):
                        res = getattr(self.client, method)(url)
                        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
            mocked_weather.assert_not_called()

    def test_other_user_favorite_returns_same_404_as_missing_id_and_never_403(self):
        """Hide other users' favorites: the response equals a missing record's.

        Status and body must both match, so a client cannot tell whether an ID
        exists. The other user's row must remain after a rejected DELETE.
        """
        self.client.credentials(**auth_headers(self.user_a))

        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            for method in ("get", "delete"):
                with self.subTest(method=method):
                    res_other = getattr(self.client, method)(self.url_b)
                    res_missing = getattr(self.client, method)(self.url_missing)

                    self.assertEqual(res_other.status_code, status.HTTP_404_NOT_FOUND)
                    self.assertNotEqual(
                        res_other.status_code, status.HTTP_403_FORBIDDEN
                    )
                    self.assertEqual(res_other.status_code, res_missing.status_code)
                    self.assertEqual(res_other.data, res_missing.data)

            mocked_weather.assert_not_called()

        self.assertTrue(FavoriteCity.objects.filter(pk=self.fav_b.pk).exists())

    def test_non_integer_pk_returns_404(self):
        """Return 404 when the URL segment is not an integer."""
        self.client.credentials(**auth_headers(self.user_a))
        res = self.client.get(reverse("favorite-city-list") + "not-an-int/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    # ------------------------------------------------------------------
    # RETRIEVE (GET)
    # ------------------------------------------------------------------

    def test_retrieve_returns_expected_shape_and_calls_weather_once(self):
        """Return the favorite with its current weather, fetching weather once."""
        self.client.credentials(**auth_headers(self.user_a))
        payload = sample_normalized_weather(self.city_a)

        with patch(
            "favorites.serializers.get_current_weather", return_value=payload
        ) as mocked_weather:
            res = self.client.get(self.url_a)

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            set(res.data.keys()),
            {"id", "city", "city_name", "country", "created_at", "current_weather"},
        )
        self.assertEqual(res.data["id"], self.fav_a.id)
        self.assertEqual(res.data["city"], self.city_a.id)
        self.assertEqual(res.data["city_name"], self.city_a.name)
        self.assertEqual(res.data["country"], self.city_a.country)

        cw = res.data["current_weather"]
        self.assertIsNotNone(cw)
        self.assertIn("units", cw)
        self.assertEqual(cw["units"]["system"], "metric")
        self.assertEqual(cw["temperature"]["current"], 20.0)
        mocked_weather.assert_called_once_with(self.city_a)

    def test_units_query_and_profile_preference_precedence(self):
        """Choose units in order: query parameter, then profile, then metric."""
        self.client.credentials(**auth_headers(self.user_a))
        payload = sample_normalized_weather(self.city_a)

        with patch(
            "favorites.serializers.get_current_weather", return_value=payload
        ):
            # Default metric.
            res_default = self.client.get(self.url_a)
            self.assertEqual(
                res_default.data["current_weather"]["units"]["system"], "metric"
            )

            # The query parameter overrides the default.
            res_imp = self.client.get(f"{self.url_a}?units=imperial")
            self.assertEqual(
                res_imp.data["current_weather"]["units"]["system"], "imperial"
            )
            self.assertNotEqual(
                res_imp.data["current_weather"]["temperature"]["current"], 20.0
            )

            # A Fahrenheit profile applies when the query parameter is omitted.
            profile = self.user_a.profile
            profile.preferred_units = Profile.TemperatureUnit.FAHRENHEIT
            profile.save(update_fields=["preferred_units"])

            res_prof = self.client.get(self.url_a)
            self.assertEqual(
                res_prof.data["current_weather"]["units"]["system"], "imperial"
            )

            # The query parameter overrides the profile.
            res_override = self.client.get(f"{self.url_a}?units=metric")
            self.assertEqual(
                res_override.data["current_weather"]["units"]["system"], "metric"
            )

    def test_invalid_units_kelvin_returns_400_without_calling_weather(self):
        """Reject an unknown ``units`` value with 400 before any weather call."""
        self.client.credentials(**auth_headers(self.user_a))
        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            res = self.client.get(f"{self.url_a}?units=kelvin")
            mocked_weather.assert_not_called()
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_weather_provider_error_subclasses_return_200_with_null_weather_and_log(
        self,
    ):
        """Keep the favorite usable when the weather provider fails.

        Every provider error must give HTTP 200 with ``current_weather`` set to
        ``None``. A WARNING log must name the exception class but never include
        the provider's message text.
        """
        self.client.credentials(**auth_headers(self.user_a))
        subclasses = [
            ProviderAuthError,
            ProviderTimeout,
            ProviderUnavailable,
            ProviderRateLimited,
            ProviderBadResponse,
            WeatherProviderError,
        ]
        secret_msg = "TOP_SECRET_PROVIDER_DETAILS_12345"

        for exc_cls in subclasses:
            cache.clear()
            with self.subTest(exc_cls=exc_cls.__name__):
                with patch(
                    "favorites.serializers.get_current_weather",
                    side_effect=exc_cls(secret_msg),
                ):
                    with self.assertLogs(
                        "favorites.serializers", level="WARNING"
                    ) as cm:
                        res = self.client.get(self.url_a)

                self.assertEqual(res.status_code, status.HTTP_200_OK)
                self.assertIsNone(res.data["current_weather"])
                self.assertEqual(res.data["id"], self.fav_a.id)

                joined_logs = "\n".join(cm.output)
                self.assertIn(exc_cls.__name__, joined_logs)
                self.assertNotIn(secret_msg, joined_logs)

    @weather_user_rate("1/min")
    def test_weather_quota_exhausted_returns_null_weather_per_user(self):
        """Return ``current_weather=None`` (never 429) once a user's quota is used.

        The quota is per user: another user still gets weather.
        """
        payload_a = sample_normalized_weather(self.city_a)
        payload_b = sample_normalized_weather(self.city_b)

        self.client.credentials(**auth_headers(self.user_a))
        with patch(
            "favorites.serializers.get_current_weather", return_value=payload_a
        ) as mocked_weather:
            first = self.client.get(self.url_a)
            second = self.client.get(self.url_a)

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(first.data["current_weather"])
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertIsNone(second.data["current_weather"])
        self.assertEqual(mocked_weather.call_count, 1)

        # Another user still has their own quota.
        self.client.credentials(**auth_headers(self.user_b))
        with patch(
            "favorites.serializers.get_current_weather", return_value=payload_b
        ) as mocked_weather_b:
            other_res = self.client.get(self.url_b)

        self.assertEqual(other_res.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(other_res.data["current_weather"])
        mocked_weather_b.assert_called_once_with(self.city_b)

    @weather_user_rate("1/min")
    def test_weather_quota_is_shared_with_weather_current_endpoint(self):
        """Share one weather budget between the weather endpoint and this view.

        Using the budget on ``/weather/current/`` leaves the favorite detail
        without weather (``None``) and without calling the weather service.
        """
        self.client.credentials(**auth_headers(self.user_a))
        weather_url = reverse("current-weather")

        with patch(
            "weather.views.get_current_weather",
            return_value=sample_normalized_weather(self.city_a),
        ):
            w_res = self.client.get(f"{weather_url}?city={self.city_a.id}")
        self.assertEqual(w_res.status_code, status.HTTP_200_OK)

        with patch("favorites.serializers.get_current_weather") as mocked_fav_weather:
            fav_res = self.client.get(self.url_a)
            mocked_fav_weather.assert_not_called()

        self.assertEqual(fav_res.status_code, status.HTTP_200_OK)
        self.assertIsNone(fav_res.data["current_weather"])

    def test_head_request_does_not_fetch_weather_for_free(self):
        """Never call the weather service for a HEAD request.

        A HEAD request is served by the GET handler. If the view only applies
        units and quota logic to ``GET``, HEAD would fetch weather for free.
        """
        self.client.credentials(**auth_headers(self.user_a))
        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            res = self.client.head(self.url_a)
            mocked_weather.assert_not_called()
        self.assertIn(
            res.status_code,
            (status.HTTP_200_OK, status.HTTP_405_METHOD_NOT_ALLOWED),
        )

    def test_retrieve_query_count_is_guarded(self):
        """Guard against N+1 regressions with an upper bound on queries."""
        self.client.credentials(**auth_headers(self.user_a))
        payload = sample_normalized_weather(self.city_a)

        with patch(
            "favorites.serializers.get_current_weather", return_value=payload
        ):
            with CaptureQueriesContext(connection) as ctx:
                res = self.client.get(self.url_a)

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        # Tighten this to the exact count once it has been verified locally.
        self.assertLessEqual(len(ctx.captured_queries), 8)

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------

    def test_delete_removes_favorite_keeps_user_and_city_and_allows_recreate(self):
        """Delete only the favorite, return 404 on repeat, and free the slot."""
        self.client.credentials(**auth_headers(self.user_a))

        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            res = self.client.delete(self.url_a)
            mocked_weather.assert_not_called()

        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(FavoriteCity.objects.filter(pk=self.fav_a.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.user_a.pk).exists())
        self.assertTrue(City.objects.filter(pk=self.city_a.pk).exists())

        # A second DELETE returns 404.
        second = self.client.delete(self.url_a)
        self.assertEqual(second.status_code, status.HTTP_404_NOT_FOUND)

        # The slot is freed, so the city can be added again.
        list_url = reverse("favorite-city-list")
        re_add = self.client.post(list_url, {"city": self.city_a.id}, format="json")
        self.assertEqual(re_add.status_code, status.HTTP_201_CREATED)

    def test_put_and_patch_return_405(self):
        """Do not support updating a favorite (delete and re-create instead)."""
        self.client.credentials(**auth_headers(self.user_a))
        for method in ("put", "patch"):
            with self.subTest(method=method):
                res = getattr(self.client, method)(self.url_a, {}, format="json")
                self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_delete_ignores_invalid_units_query_param(self):
        """Validate ``units`` only on GET: DELETE with a bad value still succeeds."""
        self.client.credentials(**auth_headers(self.user_a))
        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            res = self.client.delete(f"{self.url_a}?units=kelvin")
            mocked_weather.assert_not_called()
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
