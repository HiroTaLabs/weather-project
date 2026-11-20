from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-login-throttle-tests",
        }
    }
)
class LoginAndJWTTest(TestCase):
    """Test email/password login, JWT endpoints, and login throttling."""

    def setUp(self):
        """Create the API client, endpoint URLs, and an active test user."""
        self.client = APIClient()
        self.login_url = reverse("token_obtain_pair")
        self.refresh_url = reverse("token_refresh")
        self.verify_url = reverse("token_verify")

        self.password = "StrongPassword123!"
        
        self.user = User.objects.create_user(
            username="activeuser",
            email="active@example.com",
            password=self.password
        )
        cache.clear()
        
    def tearDown(self):
        """Clear throttle cache entries created during the test."""
        cache.clear()
        
    def _obtain_tokens(self, email=None, password=None):
        """Submit login credentials and return the API response.

        Args:
            email: Optional email address; defaults to the test user's email.
            password: Optional raw password; defaults to the test user's password.

        Returns:
            The response from the JWT token obtain endpoint.
        """
        return self.client.post(
            self.login_url,
            {
                "email": email if email is not None else self.user.email,
                "password": password if password is not None else self.password,
            },
            format="json",
        )
        
    def test_valid_credentials_return_usable_token_pair(self):
        """Valid credentials return access and refresh tokens accepted by verify."""
        response = self._obtain_tokens()
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("refresh", response.data)
        self.assertIn("access", response.data)

        refresh_token = RefreshToken(response.data["refresh"])
        self.assertEqual(str(refresh_token["user_id"]), str(self.user.pk))
        
        verify_resp = self.client.post(
            self.verify_url,
            {"token": response.data["access"]},
            format="json",
        )
        
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)

        refresh_verify_resp = self.client.post(
            self.verify_url,
            {"token": response.data["refresh"]},
            format="json",
        )
        self.assertEqual(refresh_verify_resp.status_code, status.HTTP_200_OK)
        
    def test_wrong_password_unknown_email_and_inactive_user_rejected(self):
        """Incorrect credentials and inactive accounts cannot obtain tokens."""
        User.objects.create_user(
            username="inactiveuser",
            email="inactive@example.com",
            password=self.password,
            is_active=False,
        )
        
        cases=[
            {"email": self.user.email, "password": "WrongPassword123!"},
            {"email": "unknown@example.com", "password": self.password},
            {"email": "inactive@example.com", "password": self.password},
        ]
        
        for payload in cases:
            response = self.client.post(self.login_url, payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertNotIn("refresh", response.data)
            self.assertNotIn("access", response.data)
        
    def test_login_ip_and_ip_identifier_throttles_reject_excess_with_429(self):
        """Login limits apply per IP and per IP/account identifier."""
        for i in range(10):
            resp = self.client.post(
                self.login_url,
                {"email": f"user{i}@example.com", "password": "WrongPassword123!"},
                format="json",
            )

            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

        ip_limited_resp = self.client.post(
            self.login_url,
            {"email": "extra@example.com", "password": "WrongPassword123!"},
            format="json",
        )
        self.assertEqual(ip_limited_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        
        cache.clear()
        for i in range(5):
            resp = self.client.post(
                self.login_url,
                {"email": self.user.email, "password": "WrongPassword123!"},
                format="json",
                REMOTE_ADDR="10.0.0.5",
            )
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

        ident_limited_resp = self.client.post(
            self.login_url,
            {"email": self.user.email, "password": "WrongPassword123!"},
            format="json",
            REMOTE_ADDR="10.0.0.5",
        )
        self.assertEqual(ident_limited_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        
    def test_refresh_endpoint_issues_new_access_token_for_valid_refresh_token(self):
        """A valid refresh token produces an access token that verifies."""
        login_resp = self._obtain_tokens()
        refresh_token = login_resp.data["refresh"]

        refresh_resp = self.client.post(
            self.refresh_url,
            {"refresh": refresh_token},
            format="json",
        )

        self.assertEqual(refresh_resp.status_code, status.HTTP_200_OK)
        self.assertIn("access", refresh_resp.data)
        verify_resp = self.client.post(
            self.verify_url,
            {"token": refresh_resp.data["access"]},
            format="json",
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        
    def test_expired_refresh_token_cannot_be_refreshed(self):
        """An expired refresh token is rejected by the refresh endpoint."""
        refresh_token = RefreshToken.for_user(self.user)
        refresh_token["exp"] = int(timezone.now().timestamp()) - 1
        expired_refresh = str(refresh_token)

        response = self.client.post(
            self.refresh_url,
            {"refresh": expired_refresh},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_invalid_and_blacklisted_refresh_tokens_cannot_be_refreshed(self):
        """Malformed and blacklisted refresh tokens are rejected."""
        invalid_resp = self.client.post(
            self.refresh_url,
            {"refresh": "not.a.valid.token"},
            format="json",
        )
        self.assertEqual(invalid_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        token_obj = RefreshToken.for_user(self.user)
        refresh_str = str(token_obj)
        token_obj.blacklist()
        blacklisted_resp = self.client.post(
            self.refresh_url,
            {"refresh": refresh_str},
            format="json",
        )
        self.assertEqual(blacklisted_resp.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_verify_endpoint_accepts_valid_and_rejects_invalid_or_expired_tokens(self):
        """The verify endpoint accepts valid access tokens and rejects invalid ones."""
        valid_access = str(RefreshToken.for_user(self.user).access_token)
        valid_resp = self.client.post(
            self.verify_url,
            {"token": valid_access},
            format="json",
        )
        self.assertEqual(valid_resp.status_code, status.HTTP_200_OK)

        refresh_token = RefreshToken.for_user(self.user).access_token
        refresh_token["exp"] = int(timezone.now().timestamp()) -1
        expired_access = str(refresh_token)
        
        expired_resp = self.client.post(
            self.verify_url,
            {"token": expired_access},
            format="json",
        )
        self.assertEqual(expired_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        invalid_resp = self.client.post(
            self.verify_url,
            {"token": "invalid-token"},
            format="json",
        )
        self.assertEqual(invalid_resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_verify_endpoint_rejects_token_with_tampered_signature(self):
        """A JWT with a modified signature is rejected without server error."""
        valid_access = str(RefreshToken.for_user(self.user).access_token)
        header, payload, signature = valid_access.split(".")
        replacement = "A" if signature[0] != "A" else "B"
        tampered_token = ".".join((header, payload, replacement + signature[1:]))

        response = self.client.post(
            self.verify_url,
            {"token": tampered_token},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)