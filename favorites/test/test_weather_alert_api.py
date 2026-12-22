from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from favorites.models import FavoriteCity, WeatherAlert
from locations.models import City

User = get_user_model()

LOCMEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "alerts-api-test-cache",
    }
}


def auth_headers(user) -> dict:
    """Return a Bearer ``Authorization`` header for ``user``."""
    token = RefreshToken.for_user(user).access_token
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@override_settings(CACHES=LOCMEM_CACHE)
class WeatherAlertAPITests(APITestCase):
    """Tests for listing and marking weather alerts as read."""

    def setUp(self):
        cache.clear()
        self.list_url = reverse("favorite-alert-list")
        self.read_all_url = reverse("favorite-alert-read-all")

        self.user_a = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword123!",
            is_verified=True,
        )
        self.user_b = User.objects.create_user(
            email="bob@example.com",
            username="bob",
            password="StrongPassword123!",
            is_verified=True,
        )

        self.city = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )
        self.fav_a = FavoriteCity.objects.create(user=self.user_a, city=self.city)
        self.fav_b = FavoriteCity.objects.create(user=self.user_b, city=self.city)

        self.unread_alert_a = WeatherAlert.objects.create(
            user=self.user_a,
            favorite_city=self.fav_a,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=35.0,
            sent_email=True,
            is_read=False,
        )
        self.read_alert_a = WeatherAlert.objects.create(
            user=self.user_a,
            favorite_city=self.fav_a,
            alert_type=WeatherAlert.AlertType.COLD,
            temperature_c=-2.0,
            sent_email=False,
            is_read=True,
        )
        self.unread_alert_b = WeatherAlert.objects.create(
            user=self.user_b,
            favorite_city=self.fav_b,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=38.0,
            sent_email=True,
            is_read=False,
        )

    def tearDown(self):
        cache.clear()

    def _read_url(self, alert_id: int) -> str:
        return reverse("favorite-alert-read", kwargs={"pk": alert_id})

    # ------------------------------------------------------------------
    # AUTHENTICATION & OWNERSHIP
    # ------------------------------------------------------------------

    def test_anonymous_requests_return_401(self):
        """Reject unauthenticated access to list and mark-read endpoints."""
        self.assertEqual(
            self.client.get(self.list_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.post(self._read_url(self.unread_alert_a.pk)).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.post(self.read_all_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_list_returns_only_authenticated_user_alerts(self):
        """Scope GET /alerts/ strictly to the current user's alerts."""
        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = {item["id"] for item in response.data}
        self.assertEqual(returned_ids, {self.unread_alert_a.pk, self.read_alert_a.pk})
        self.assertNotIn(self.unread_alert_b.pk, returned_ids)

    def test_mark_read_rejects_other_users_alert_with_404(self):
        """Prevent a user from marking another user's alert as read."""
        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.post(self._read_url(self.unread_alert_b.pk))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.unread_alert_b.refresh_from_db()
        self.assertFalse(self.unread_alert_b.is_read)

    # ------------------------------------------------------------------
    # FILTERING & UNIT CONVERSION
    # ------------------------------------------------------------------

    def test_list_filters_by_is_read(self):
        """Support ?is_read=false and ?is_read=true query filtering."""
        self.client.credentials(**auth_headers(self.user_a))

        unread_res = self.client.get(self.list_url, {"is_read": "false"})
        self.assertEqual(unread_res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [row["id"] for row in unread_res.data],
            [self.unread_alert_a.pk]
        )

        read_res = self.client.get(self.list_url, {"is_read": "true"})
        self.assertEqual(read_res.status_code, status.HTTP_200_OK)
        self.assertEqual([row["id"] for row in read_res.data], [self.read_alert_a.pk])

    def test_list_converts_temperature_using_units_query_param(self):
        """Convert temperature_c to imperial when ?units=imperial is requested."""
        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.get(
            self.list_url,
            {"is_read": "false", "units": "imperial"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item = response.data[0]
        self.assertEqual(float(item["temperature_c"]), 35.0)
        self.assertEqual(item["temperature"], 95.0)
        self.assertEqual(item["unit"], "°F")

    # ------------------------------------------------------------------
    # MARK AS READ
    # ------------------------------------------------------------------

    def test_mark_single_alert_as_read_is_idempotent(self):
        """Mark a single alert as read and keep 200 on repeated POST calls."""
        self.client.credentials(**auth_headers(self.user_a))
        url = self._read_url(self.unread_alert_a.pk)

        first = self.client.post(url)
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertTrue(first.data["is_read"])

        second = self.client.post(url)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertTrue(second.data["is_read"])

        self.unread_alert_a.refresh_from_db()
        self.assertTrue(self.unread_alert_a.is_read)

    def test_mark_all_alerts_as_read_only_affects_current_user(self):
        """Mark only the authenticated user's unread alerts as read."""
        extra_unread = WeatherAlert.objects.create(
            user=self.user_a,
            favorite_city=self.fav_a,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=33.0,
            is_read=False,
        )

        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.post(self.read_all_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"updated": 2})

        self.unread_alert_a.refresh_from_db()
        extra_unread.refresh_from_db()
        self.unread_alert_b.refresh_from_db()
        self.assertTrue(self.unread_alert_a.is_read)
        self.assertTrue(extra_unread.is_read)
        self.assertFalse(self.unread_alert_b.is_read)
