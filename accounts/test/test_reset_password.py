import re
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from accounts.throttles import PasswordResetIPThrottle
from accounts.tokens import PasswordResetToken

User = get_user_model()


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-reset-password-throttle-tests",
        }
    },
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class RequestPasswordResetTest(TestCase):
    """Test password-reset request behavior, email capture, and dual throttles."""

    def setUp(self):
        """Create a user and start every test with an empty cache and outbox."""
        self.client = APIClient()
        self.url = reverse("reset-password")
        self.user = User.objects.create_user(
            username="resetuser",
            email="reset@example.com",
            password="OldPassword123!",
        )
        cache.clear()
        mail.outbox.clear()

    def tearDown(self):
        """Clear throttle state and captured emails after each test."""
        cache.clear()
        mail.outbox.clear()

    def test_same_generic_response_for_existing_and_unknown_accounts(self):
        """Existing and unknown emails get identical responses.

        This prevents the endpoint from revealing which emails are registered.
        Different IPs are used so the throttles do not interfere.
        """
        existing_resp = self.client.post(
            self.url,
            {"email": self.user.email},
            format="json",
            REMOTE_ADDR="198.51.100.1",
        )

        unknown_resp = self.client.post(
            self.url,
            {"email": "unknown@example.com"},
            format="json",
            REMOTE_ADDR="198.51.100.2",
        )

        self.assertEqual(existing_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(unknown_resp.status_code, status.HTTP_200_OK)

        self.assertEqual(existing_resp.data, unknown_resp.data)

    def test_reset_email_sent_only_for_existing_account_with_token_url(self):
        """An email is sent only to a real account and contains a confirm URL.

        The URL path must start with the reset-confirm route and end with a
        non-empty token.
        """
        self.client.post(
            self.url,
            {"email": "unknown@example.com"},
            format="json",
            REMOTE_ADDR="198.51.100.10",
        )
        self.assertEqual(len(mail.outbox), 0)

        response = self.client.post(
            self.url,
            {"email": self.user.email},
            format="json",
            REMOTE_ADDR="198.51.100.11",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)

        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.to, [self.user.email])

        _match = re.search(r"https?://\S+", sent_email.body)
        self.assertIsNotNone(_match)

        confirm_url = _match.group(0)
        parsed_path = urlparse(confirm_url).path
        url_template = reverse(
            "reset-password-confirm", kwargs={"token": "placeholder"}
        )
        expected_prefix = url_template.split("placeholder", maxsplit=1)[0]

        self.assertTrue(parsed_path.startswith(expected_prefix))
        token = parsed_path[len(expected_prefix) :].rstrip("/")
        self.assertTrue(len(token) > 0)

    def test_invalid_or_missing_email_rejected_without_sending_email(self):
        """Missing, empty, or malformed emails return 400 and send nothing."""
        invalid_payloads = [
            {},
            {"email": ""},
            {"email": "not-an-email"},
        ]

        for idx, payload in enumerate(invalid_payloads):
            response = self.client.post(
                self.url,
                payload,
                format="json",
                REMOTE_ADDR=f"198.51.100.{20 + idx}",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(len(mail.outbox), 0)

    def test_ip_and_ip_email_throttles_enforced_independently(self):
        """Both throttles work on their own.

        First, the per-IP throttle blocks many different emails from one IP.
        Then the per-IP-and-email throttle (with the IP limit raised) blocks
        repeated requests for the same email, while a different email from
        the same IP is still allowed.
        """
        limit = 5

        for i in range(limit):
            resp = self.client.post(
                self.url,
                {"email": f"ip-target-{i}@example.com"},
                format="json",
                REMOTE_ADDR="198.51.100.50",
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        ip_blocked = self.client.post(
            self.url,
            {"email": "ip-another@example.com"},
            format="json",
            REMOTE_ADDR="198.51.100.50",
        )
        self.assertEqual(ip_blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        cache.clear()
        fixed_ip = "203.0.113.50"

        with patch.object(PasswordResetIPThrottle, "rate", "100/hour"):
            for _ in range(limit):
                resp = self.client.post(
                    self.url,
                    {"email": self.user.email},
                    format="json",
                    REMOTE_ADDR=fixed_ip,
                )
                self.assertEqual(resp.status_code, status.HTTP_200_OK)

            different_email_ok = self.client.post(
                self.url,
                {"email": "other-fresh@example.com"},
                format="json",
                REMOTE_ADDR=fixed_ip,
            )
            self.assertEqual(different_email_ok.status_code, status.HTTP_200_OK)

            ip_email_blocked = self.client.post(
                self.url,
                {"email": self.user.email},
                format="json",
                REMOTE_ADDR=fixed_ip,
            )
            self.assertEqual(
                ip_email_blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS
            )


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-reset-password-confirm-throttle-tests",
        }
    }
)
class ConfirmPasswordResetTest(TestCase):
    """Test confirming a password reset with a token and a new password."""

    def setUp(self):
        """Create a user and define the passwords used across tests."""
        self.client = APIClient()
        self.login_url = reverse("token_obtain_pair")
        self.initial_password = "OldPassword123!"
        self.new_password = "NewPassword789$"

        self.user = User.objects.create_user(
            username="resetuser",
            email="reset@example.com",
            password=self.initial_password,
        )
        cache.clear()

    def tearDown(self):
        """Clear throttle state after each test."""
        cache.clear()

    def _confirm_url(self, token):
        """Return the confirm URL for the given token string."""
        return reverse("reset-password-confirm", kwargs={"token": token})

    def _valid_payload(self, **overrides):
        """Return a valid request body, with optional field overrides."""
        data = {
            "new_password": self.new_password,
            "confirm_password": self.new_password,
        }
        data.update(overrides)
        return data

    def _assert_password_unchanged(self):
        """Assert the user's password is still the initial one."""
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.initial_password))

    def test_valid_token_and_matching_strong_passwords_succeed(self):
        """A valid token with matching, policy-compliant passwords resets it."""
        token = str(PasswordResetToken.for_user(self.user))
        response = self.client.post(
            self._confirm_url(token),
            self._valid_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(self.user.check_password(self.initial_password))

    def test_new_password_works_for_login_and_token_reuse_is_prevented(self):
        """After a reset the new password logs in, and the token is single-use.

        The token carries a fingerprint of the old password hash, so once the
        password changes the same token must be rejected and must not
        overwrite the new password.
        """
        token = str(PasswordResetToken.for_user(self.user))
        first_resp = self.client.post(
            self._confirm_url(token),
            self._valid_payload(),
            format="json",
        )
        self.assertEqual(first_resp.status_code, status.HTTP_200_OK, first_resp.data)

        login_resp = self.client.post(
            self.login_url,
            {"email": self.user.email, "password": self.new_password},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)

        reuse_resp = self.client.post(
            self._confirm_url(token),
            {
                "new_password": "AnotherPassword999@",
                "confirm_password": "AnotherPassword999@",
            },
            format="json",
        )
        self.assertEqual(reuse_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("token", reuse_resp.data)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))

    def test_invalid_expired_wrong_type_or_missing_claims_rejected(self):
        """Bad tokens are rejected with a ``token`` error and change nothing.

        Cases: tampered signature, expired token, wrong token type (an access
        token), a reset token missing its ``pwd_hash`` claim, and garbage.
        """
        valid_token = PasswordResetToken.for_user(self.user)

        header, payload, signature = str(valid_token).split(".")
        tampered_token = f"{header}.{payload}.{'A' * len(signature)}"

        expired_token_obj = PasswordResetToken.for_user(self.user)
        expired_token_obj.set_exp(lifetime=timedelta(seconds=-10))
        expired_token = str(expired_token_obj)

        wrong_type_token = str(AccessToken.for_user(self.user))

        missing_claim_token_obj = PasswordResetToken.for_user(self.user)
        del missing_claim_token_obj["pwd_hash"]
        missing_claim_token = str(missing_claim_token_obj)

        bad_tokens = {
            "tampered_signature": tampered_token,
            "expired": expired_token,
            "wrong_type": wrong_type_token,
            "missing_pwd_hash_claim": missing_claim_token,
            "completely_invalid": "completely-invalid-token",
        }

        for name, bad_token in bad_tokens.items():
            with self.subTest(case=name):
                resp = self.client.post(
                    self._confirm_url(bad_token),
                    self._valid_payload(),
                    format="json",
                )
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("token", resp.data)

        self._assert_password_unchanged()

    def test_deleted_or_non_existent_user_token_rejected(self):
        """A token for a deleted user is rejected with a ``token`` error."""
        temp_user = User.objects.create_user(
            username="deletedresetuser",
            email="deletedreset@example.com",
            password=self.initial_password,
        )

        deleted_user_token = str(PasswordResetToken.for_user(temp_user))
        temp_user.delete()

        deleted_resp = self.client.post(
            self._confirm_url(deleted_user_token),
            self._valid_payload(),
            format="json",
        )
        self.assertEqual(deleted_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("token", deleted_resp.data)

        self._assert_password_unchanged()

    def test_mismatched_missing_or_policy_invalid_passwords_rejected(self):
        """Bad password input is rejected, with the error on the right field.

        Each case also checks that the existing password stays unchanged.
        """
        token = str(PasswordResetToken.for_user(self.user))

        cases = {
            "mismatched_confirmation": (
                self._valid_payload(confirm_password="DifferentPassword789$"),
                "confirm_password",
            ),
            "empty_body": ({}, "new_password"),
            "blank_new_password": (
                self._valid_payload(new_password=""),
                "new_password",
            ),
            "blank_confirm_password": (
                self._valid_payload(confirm_password=""),
                "confirm_password",
            ),
            "too_weak": (
                {"new_password": "weak", "confirm_password": "weak"},
                "new_password",
            ),
            "no_uppercase": (
                {"new_password": "nouppercase1!", "confirm_password": "nouppercase1!"},
                "new_password",
            ),
        }

        for name, (payload, error_key) in cases.items():
            with self.subTest(case=name):
                resp = self.client.post(
                    self._confirm_url(token),
                    payload,
                    format="json",
                )
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(error_key, resp.data)

        self._assert_password_unchanged()

    def test_ip_throttle_rejects_excessive_attempts(self):
        """The 11th request from one IP within the window gets a 429.

        A mismatched confirmation is used so no request succeeds, which keeps
        the token valid and isolates the throttle behavior.
        """
        token = str(PasswordResetToken.for_user(self.user))
        url = self._confirm_url(token)
        payload = self._valid_payload(confirm_password="MismatchPassword1")

        limit = 10
        for _ in range(limit):
            resp = self.client.post(
                url,
                payload,
                format="json",
                REMOTE_ADDR="198.51.100.77",
            )
            self.assertNotEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        blocked_resp = self.client.post(
            url,
            payload,
            format="json",
            REMOTE_ADDR="198.51.100.77",
        )
        self.assertEqual(blocked_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
