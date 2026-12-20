from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from favorites.models import FavoriteCity
from locations.models import City

User = get_user_model()

LOCMEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "favorites-api-test-cache",
    }
}

WRITE_THROTTLE_OVERRIDE = {
    "DEFAULT_THROTTLE_RATES": {
        "favorites_write": "3/minute",
        "weather_anon": "60/minute",
        "weather_user": "120/minute",
    }
}


def create_cities(count: int, start_geoname_id: int = 300000) -> list[City]:
    """Create ``count`` cities with unique ``geoname_id`` values."""
    return [
        City.objects.create(
            geoname_id=start_geoname_id + i,
            name=f"City {i + 1}",
            country="IR" if i % 2 == 0 else "DE",
            lat=35.0 + i * 0.1,
            lon=51.0 + i * 0.1,
        )
        for i in range(count)
    ]


def auth_headers(user) -> dict:
    token = RefreshToken.for_user(user).access_token
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@override_settings(CACHES=LOCMEM_CACHE, REST_FRAMEWORK=WRITE_THROTTLE_OVERRIDE)
class FavoriteListCreateAPITests(APITestCase):
    """Tests for ``GET`` and ``POST`` on ``favorite-city-list``."""

    def setUp(self):
        cache.clear()
        self.url = reverse("favorite-city-list")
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
        self.cities = create_cities(6)

    def tearDown(self):
        cache.clear()

    # ------------------------------------------------------------------
    # AUTHENTICATION
    # ------------------------------------------------------------------

    def test_anonymous_get_and_post_return_401_without_creating(self):
        for method in ("get", "post"):
            with self.subTest(method=method):
                requester = getattr(self.client, method)
                payload = {"city": self.cities[0].id} if method == "post" else None
                response = (
                    requester(self.url, payload, format="json")
                    if payload is not None
                    else requester(self.url)
                )
                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(FavoriteCity.objects.count(), 0)

    def test_invalid_bearer_token_returns_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid.token.value")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_disallowed_methods_return_405(self):
        self.client.credentials(**auth_headers(self.user_a))
        for method in ("put", "patch", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(self.url, {}, format="json")
                self.assertEqual(
                    response.status_code,
                    status.HTTP_405_METHOD_NOT_ALLOWED
                )

    # ------------------------------------------------------------------
    # LIST (GET)
    # ------------------------------------------------------------------

    def test_empty_list_returns_plain_json_list(self):
        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        self.assertEqual(response.data, [])

    def test_list_returns_only_current_user_favorites_and_expected_shape(self):
        fav_other = FavoriteCity.objects.create(user=self.user_b, city=self.cities[5])
        fav_a = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])

        self.client.credentials(**auth_headers(self.user_a))
        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            response = self.client.get(self.url)
            mocked_weather.assert_not_called()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        item = response.data[0]
        self.assertEqual(
            set(item.keys()),
            {"url", "id", "city", "city_name", "country", "created_at"},
        )
        self.assertNotIn("user", item)
        self.assertNotIn("current_weather", item)
        self.assertEqual(item["id"], fav_a.id)
        self.assertNotEqual(item["id"], fav_other.id)

        expected_detail_url = self.request_abs_detail_url(fav_a.id)
        self.assertEqual(item["url"], expected_detail_url)

    def request_abs_detail_url(self, fav_id: int) -> str:
        rel = reverse("favorite-city-detail", kwargs={"pk": fav_id})
        return f"http://testserver{rel}"

    def test_list_ordering_newest_first_and_tie_breaker_by_id(self):
        older = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        tie_1 = FavoriteCity.objects.create(user=self.user_a, city=self.cities[1])
        tie_2 = FavoriteCity.objects.create(user=self.user_a, city=self.cities[2])

        now = timezone.now()
        FavoriteCity.objects.filter(pk=older.pk).update(
            created_at=now - timedelta(hours=1)
        )
        FavoriteCity.objects.filter(pk__in=[tie_1.pk, tie_2.pk]).update(created_at=now)

        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.get(self.url)
        ids = [row["id"] for row in response.data]
        self.assertEqual(ids, [tie_2.id, tie_1.id, older.id])

    def test_list_query_count_constant_for_1_and_5_favorites(self):
        self.client.credentials(**auth_headers(self.user_a))
        FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])

        with CaptureQueriesContext(connection) as q_one:
            res_one = self.client.get(self.url)
        self.assertEqual(res_one.status_code, status.HTTP_200_OK)

        for city in self.cities[1:5]:
            FavoriteCity.objects.create(user=self.user_a, city=city)

        with CaptureQueriesContext(connection) as q_five:
            res_five = self.client.get(self.url)
        self.assertEqual(res_five.status_code, status.HTTP_200_OK)

        self.assertEqual(len(q_one.captured_queries), len(q_five.captured_queries))

    @override_settings(
        REST_FRAMEWORK={
            "DEFAULT_THROTTLE_RATES": {
                "favorites_write": "1/minute",
                "weather_anon": "60/minute",
                "weather_user": "120/minute",
            }
        }
    )
    def test_repeated_get_requests_are_not_throttled_by_write_throttle(self):
        self.client.credentials(**auth_headers(self.user_a))
        for _ in range(5):
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, status.HTTP_200_OK)

    # ------------------------------------------------------------------
    # CREATE (POST)
    # ------------------------------------------------------------------

    def test_create_favorite_ignores_user_and_readonly_fields(self):
        self.client.credentials(**auth_headers(self.user_a))
        payload = {
            "city": self.cities[0].id,
            "user": self.user_b.id,
            "id": 99999,
            "city_name": "FakeName",
            "country": "XX",
            "created_at": "2000-01-01T00:00:00Z",
            "url": "http://example.com/fake/",
        }
        with patch("favorites.serializers.get_current_weather") as mocked_weather:
            response = self.client.post(self.url, payload, format="json")
            mocked_weather.assert_not_called()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        fav = FavoriteCity.objects.get(pk=response.data["id"])
        self.assertEqual(fav.user, self.user_a)
        self.assertEqual(fav.city, self.cities[0])
        self.assertEqual(response.data["city_name"], self.cities[0].name)
        self.assertEqual(response.data["country"], self.cities[0].country)

    def test_invalid_city_values_return_400_under_city_key(self):
        self.client.credentials(**auth_headers(self.user_a))
        invalid_cases = [
            ("missing", {}),
            ("null", {"city": None}),
            ("empty_str", {"city": ""}),
            ("alpha", {"city": "abc"}),
            ("unknown_id", {"city": 999999}),
            ("zero", {"city": 0}),
            ("negative", {"city": -5}),
            ("float", {"city": 1.5}),
            ("list", {"city": [1]}),
        ]
        for label, payload in invalid_cases:
            with self.subTest(case=label):
                response = self.client.post(self.url, payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("city", response.data)

    def test_duplicate_favorite_returns_400_and_other_user_can_favorite_same_city(self):
        FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])

        self.client.credentials(**auth_headers(self.user_a))
        dup_res = self.client.post(self.url, {"city": self.cities[0].id}, format="json")
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("city", dup_res.data)
        self.assertEqual(
            FavoriteCity.objects.filter(user=self.user_a, city=self.cities[0]).count(),
            1,
        )

        self.client.credentials(**auth_headers(self.user_b))
        other_res = self.client.post(
            self.url,
            {"city": self.cities[0].id},
            format="json"
        )
        self.assertEqual(other_res.status_code, status.HTTP_201_CREATED)

    # ------------------------------------------------------------------
    # LIMIT
    # ------------------------------------------------------------------

    @patch.object(FavoriteCity, "MAX_FAVORITES_PER_USER", 2)
    def test_limit_enforced_and_duplicate_takes_precedence_over_limit(self):
        self.client.credentials(**auth_headers(self.user_a))

        r1 = self.client.post(self.url, {"city": self.cities[0].id}, format="json")
        r2 = self.client.post(self.url, {"city": self.cities[1].id}, format="json")
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)

        # Duplicate at limit should report error under "city"
        # (validate runs before create)
        dup_at_limit = self.client.post(
            self.url,
            {"city": self.cities[0].id},
            format="json"
        )
        self.assertEqual(dup_at_limit.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("city", dup_at_limit.data)

        # Third distinct city exceeds limit of 2
        r3 = self.client.post(self.url, {"city": self.cities[2].id}, format="json")
        self.assertEqual(r3.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(FavoriteCity.objects.filter(user=self.user_a).count(), 2)

        # Deleting one frees a slot
        FavoriteCity.objects.filter(pk=r1.data["id"]).delete()
        r4 = self.client.post(self.url, {"city": self.cities[2].id}, format="json")
        self.assertEqual(r4.status_code, status.HTTP_201_CREATED)

        # Other user is unaffected
        self.client.credentials(**auth_headers(self.user_b))
        r_other = self.client.post(self.url, {"city": self.cities[0].id}, format="json")
        self.assertEqual(r_other.status_code, status.HTTP_201_CREATED)

    def test_real_limit_is_five(self):
        self.client.credentials(**auth_headers(self.user_a))
        for city in self.cities[:5]:
            res = self.client.post(self.url, {"city": city.id}, format="json")
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        sixth = self.client.post(self.url, {"city": self.cities[5].id}, format="json")
        self.assertEqual(sixth.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(FavoriteCity.objects.filter(user=self.user_a).count(), 5)

    # ------------------------------------------------------------------
    # CONCURRENCY AND INTEGRITY
    # ------------------------------------------------------------------

    def test_integrity_error_on_create_returns_400_under_city(self):
        self.client.credentials(**auth_headers(self.user_a))
        with patch.object(
            FavoriteCity.objects,
            "create",
            side_effect=IntegrityError("duplicate key"),
        ):
            response = self.client.post(
                self.url,
                {"city": self.cities[0].id},
                format="json"
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("city", response.data)

    def test_user_row_locked_with_select_for_update_inside_atomic(self):
        self.client.credentials(**auth_headers(self.user_a))
        locked = {"called": False}

        # Spy on select_for_update via get_user_model().objects
        from django.contrib.auth import get_user_model

        user_model = get_user_model()
        orig_select_for_update = user_model.objects.select_for_update

        def spy_select_for_update(*args, **kwargs):
            locked["called"] = True
            return orig_select_for_update(*args, **kwargs)

        with patch.object(
            user_model.objects,
            "select_for_update",
            side_effect=spy_select_for_update
        ):
            response = self.client.post(
                self.url,
                {"city": self.cities[0].id},
                format="json"
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(locked["called"])
