from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from locations.models import City

User = get_user_model()

LOCMEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "account-profile-test-cache",
    }
}


def auth_headers(user) -> dict:
    """Return a Bearer Authorization header for ``user``."""
    token = RefreshToken.for_user(user).access_token
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@override_settings(
    CACHES=LOCMEM_CACHE,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class AccountProfileAPITests(APITestCase):
    """Tests for GET/PATCH /api/accounts/profile/ and related flows."""

    def setUp(self):
        cache.clear()
        self.url = reverse("profile")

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

        self.city_tehran = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )
        self.city_berlin = City.objects.create(
            geoname_id=2950159,
            name="Berlin",
            country="DE",
            lat=52.52,
            lon=13.405,
        )

    def tearDown(self):
        cache.clear()

    # ------------------------------------------------------------------
    # AUTHENTICATION & READ
    # ------------------------------------------------------------------

    def test_anonymous_get_and_patch_return_401(self):
        """Reject unauthenticated profile reads and updates."""
        self.assertEqual(
            self.client.get(self.url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.patch(
                self.url, {"email_weather_updates": True}, format="json"
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_get_profile_returns_current_user_data_and_profile(self):
        """Return the authenticated user's identity and weather preferences."""
        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "alice")
        self.assertEqual(response.data["email"], "alice@example.com")
        self.assertTrue(response.data["is_verified"])
        self.assertIn("preferred_units", response.data)
        self.assertIn("email_weather_updates", response.data)
