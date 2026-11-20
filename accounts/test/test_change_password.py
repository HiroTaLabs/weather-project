from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-change-password-throttle-tests",
        }
    }
)
class ChangePasswordTest(TestCase):
    """Test password changes, validation, authentication, and rate limits."""

    def setUp(self):
        """Create the API client, endpoint URLs, and a user with a known password."""
        self.client = APIClient()
        self.url = reverse("change-password")
        self.login_url = reverse("token_obtain_pair")
        self.old_password = "OldPassword123!"
        self.new_password = "NewPassword456@"
        self.user = User.objects.create_user(
            username="changepwduser",
            email="changepwd@example.com",
            password=self.old_password,
        )
        cache.clear()

    def tearDown(self):
        """Clear the isolated throttle cache after each test."""
        cache.clear()

    def _authenticate(self):
        """Authenticate the client with an access token for the test user."""
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")

    def _valid_payload(self, **overrides):
        """Return valid password-change data with optional field overrides.

        Args:
            **overrides: Password fields to replace for a particular test case.

        Returns:
            A dictionary with the current password and the new password pair.
        """
        payload = {
            "old_password": self.old_password,
            "new_password": self.new_password,
            "new_password1": self.new_password,
        }
        payload.update(overrides)
        return payload

    def test_requires_authentication(self):
        """Reject password-change requests without a valid access token."""
        response = self.client.post(self.url, self._valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_valid_change_password_succeeds(self):
        """Accept valid input and persist the new hashed password."""
        self._authenticate()
        response = self.client.post(self.url, self._valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(self.user.check_password(self.old_password))

    def test_invalid_inputs_are_rejected_without_changing_password(self):
        """Reject wrong or missing values, mismatches, and weak new passwords."""
        self._authenticate()
        invalid_cases = [
            {"old_password": "WrongOldPassword123!"},
            {"new_password1": "DifferentPassword456!"},
            {"old_password": ""},
            {"new_password": "", "new_password1": ""},
            {"new_password": "weak", "new_password1": "weak"},
            {"new_password": "alllowercase!", "new_password1": "alllowercase!"},
        ]

        for overrides in invalid_cases:
            cache.clear()
            response = self.client.post(
                self.url,
                self._valid_payload(**overrides),
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.old_password))

    def test_new_password_works_for_login_and_old_password_fails(self):
        """Verify the new password can log in and the old password cannot."""
        self._authenticate()
        change_response = self.client.post(
            self.url,
            self._valid_payload(),
            format="json",
        )
        self.assertEqual(change_response.status_code, status.HTTP_200_OK)

        self.client.credentials()
        old_login_response = self.client.post(
            self.login_url,
            {"email": self.user.email, "password": self.old_password},
            format="json",
        )
        self.assertEqual(
            old_login_response.status_code, status.HTTP_401_UNAUTHORIZED
        )

        new_login_response = self.client.post(
            self.login_url,
            {"email": self.user.email, "password": self.new_password},
            format="json",
        )
        self.assertEqual(new_login_response.status_code, status.HTTP_200_OK)
        self.assertIn("access", new_login_response.data)

    def test_ip_throttle_rejects_excess_requests(self):
        """Enforce the IP-wide limit across distinct authenticated accounts."""
        payload = {
            "old_password": self.old_password,
            "new_password": self.new_password,
            "new_password1": self.new_password,
        }

        for index in range(10):
            user = User.objects.create_user(
                username=f"ipchangeuser{index}",
                email=f"ipchange{index}@example.com",
                password=self.old_password,
            )
            access_token = str(RefreshToken.for_user(user).access_token)
            self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
            response = self.client.post(
                self.url,
                payload,
                format="json",
                REMOTE_ADDR="198.51.100.10",
            )
            self.assertEqual(response.status_code, status.HTTP_200_OK)

        final_user = User.objects.create_user(
            username="ipchangeuser-final",
            email="ipchange-final@example.com",
            password=self.old_password,
        )
        final_access_token = str(RefreshToken.for_user(final_user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {final_access_token}")
        limited_response = self.client.post(
            self.url,
            payload,
            format="json",
            REMOTE_ADDR="198.51.100.10",
        )
        self.assertEqual(
            limited_response.status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )

    def test_user_throttle_rejects_excess_requests_across_ips(self):
        """Enforce the per-account limit even when the client's IP changes."""
        self._authenticate()
        invalid_payload = self._valid_payload(old_password="IncorrectOldPassword!")

        for index in range(5):
            response = self.client.post(
                self.url,
                invalid_payload,
                format="json",
                REMOTE_ADDR=f"198.51.100.{index + 1}",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        limited_response = self.client.post(
            self.url,
            invalid_payload,
            format="json",
            REMOTE_ADDR="203.0.113.200",
        )
        self.assertEqual(
            limited_response.status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )