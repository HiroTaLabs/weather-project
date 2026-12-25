from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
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
