from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken

from favorites.models import FavoriteCity, WeatherAlert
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
        self.assertIsInstance(response.data["is_verified"], bool)
        self.assertIs(response.data["is_verified"], True)
        self.assertIn("preferred_units", response.data)
        self.assertIn("email_weather_updates", response.data)

    # ------------------------------------------------------------------
    # UPDATE PREFERENCES, NAME & CITY
    # ------------------------------------------------------------------

    def test_patch_updates_name_city_and_weather_preferences(self):
        """Update first/last name, city, and weather alert settings."""
        self.client.credentials(**auth_headers(self.user_a))
        payload = {
            "first_name": "Alice",
            "last_name": "Smith",
            "city": self.city_tehran.id,
            "preferred_units": "F",
            "email_weather_updates": True,
        }
        response = self.client.patch(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user_a.refresh_from_db()
        self.user_a.profile.refresh_from_db()

        self.assertEqual(self.user_a.first_name, "Alice")
        self.assertEqual(self.user_a.last_name, "Smith")
        self.assertEqual(self.user_a.profile.city_id, self.city_tehran.id)
        self.assertEqual(self.user_a.profile.preferred_units, "F")
        self.assertTrue(self.user_a.profile.email_weather_updates)
        self.assertEqual(len(mail.outbox), 0)

    def test_patch_ignores_readonly_username_and_rejects_invalid_city(self):
        """Keep username immutable and reject unknown city IDs with 400."""
        self.client.credentials(**auth_headers(self.user_a))

        res_username = self.client.patch(
            self.url, {"username": "hacked"}, format="json"
        )
        self.assertEqual(res_username.status_code, status.HTTP_200_OK)
        self.user_a.refresh_from_db()
        self.assertEqual(self.user_a.username, "alice")

        res_city = self.client.patch(self.url, {"city": 999999}, format="json")
        self.assertEqual(res_city.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("city", res_city.data)

    # ------------------------------------------------------------------
    # EMAIL CHANGE, RE-VERIFICATION & TOKEN BLACKLISTING
    # ------------------------------------------------------------------

    def test_patch_rejects_duplicate_email_case_insensitively(self):
        """Reject an email already owned by another user with 400."""
        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.patch(
            self.url, {"email": "BOB@example.com"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)
        self.user_a.refresh_from_db()
        self.assertEqual(self.user_a.email, "alice@example.com")

    def test_patch_same_email_does_not_reset_verification_or_send_mail(self):
        """Keep is_verified=True and send no email when submitted email matches."""
        self.client.credentials(**auth_headers(self.user_a))
        response = self.client.patch(
            self.url, {"email": "alice@example.com"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user_a.refresh_from_db()
        self.assertTrue(self.user_a.is_verified)
        self.assertEqual(len(mail.outbox), 0)

    def test_patch_new_email_resets_verification_blacklists_tokens_and_sends_mail(self):
        """Reset is_verified, blacklist old refresh tokens, and send activation link."""
        refresh = RefreshToken.for_user(self.user_a)
        old_jti = refresh["jti"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
        response = self.client.patch(
            self.url, {"email": "alice.new@example.com"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user_a.refresh_from_db()
        self.assertEqual(self.user_a.email, "alice.new@example.com")
        self.assertFalse(self.user_a.is_verified)

        outstanding = OutstandingToken.objects.filter(
            user=self.user_a,
            jti=old_jti
        ).first()
        self.assertIsNotNone(outstanding)
        self.assertTrue(
            BlacklistedToken.objects.filter(token=outstanding).exists()
        )

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["alice.new@example.com"])
        self.assertIn("/api/accounts/send-activation/confirm/", mail.outbox[0].body)

    # ------------------------------------------------------------------
    # CROSS-APP INTEGRATION WITH ALERTS
    # ------------------------------------------------------------------

    def test_profile_preferred_units_applies_to_alert_list(self):
        """Reflect updated preferred_units on GET /api/favorites/alerts/."""
        fav = FavoriteCity.objects.create(user=self.user_a, city=self.city_berlin)
        WeatherAlert.objects.create(
            user=self.user_a,
            favorite_city=fav,
            alert_type=WeatherAlert.AlertType.HEAT,
            temperature_c=30.0,
        )

        self.client.credentials(**auth_headers(self.user_a))
        self.client.patch(self.url, {"preferred_units": "F"}, format="json")

        alerts_res = self.client.get(reverse("favorite-alert-list"))
        self.assertEqual(alerts_res.status_code, status.HTTP_200_OK)
        self.assertEqual(alerts_res.data[0]["temperature"], 86.0)
