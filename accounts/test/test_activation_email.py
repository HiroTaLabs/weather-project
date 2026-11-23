import re
from datetime import timedelta
from urllib.parse import urlparse
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken

from accounts.tokens import SendActivationToken, PasswordResetToken

User = get_user_model()

SEND_ROUTES = ("activation", "resend-activation")


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-send-activation-throttle-tests",
        }
    },
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class SendActivationTest(TestCase):
    """Test authentication, email delivery, rejection, and throttling."""

    def setUp(self):
        """Create an unverified user and start with an empty cache and outbox."""
        self.client = APIClient()
        self.password = "StrongPassword123!"
        self.user = self._create_user("activationuser")
        cache.clear()
        mail.outbox.clear()

    def tearDown(self):
        """Clear throttle state and captured emails after each test."""
        cache.clear()
        mail.outbox.clear()

    def _create_user(self, name, **extra_fields):
        """Create a user whose email is derived from the given name.

        Args:
            name: Used as the username and as the local part of the email.
            **extra_fields: Extra model fields, such as ``is_verified=True``.

        Returns:
            The newly created user.
        """
        return User.objects.create_user(
            username=name,
            email=f"{name}@example.com",
            password=self.password,
            **extra_fields,
        )

    def _authenticate(self, user):
        """Authenticate the client as the given user with a Bearer access token."""
        access = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def _post(self, route, ip="198.51.100.1", data=None):
        """POST to a send/resend route from a given client IP.

        Args:
            route: URL name, ``"activation"`` or ``"resend-activation"``.
            ip: Value used as ``REMOTE_ADDR`` for the IP throttle.
            data: Optional request body; defaults to an empty body.

        Returns:
            The API response.
        """
        return self.client.post(
            reverse(route),
            data or {},
            format="json",
            REMOTE_ADDR=ip,
        )

    def _confirm_path_and_token(self, message):
        """Extract the confirmation URL path and token from an email.

        Args:
            message: A message from ``mail.outbox``.

        Returns:
            A tuple of the URL path and the token it contains.
        """
        match = re.search(r"https?://\S+", message.body)
        self.assertIsNotNone(match)

        path = urlparse(match.group(0)).path
        template = reverse("activation-confirm", kwargs={"token": "placeholder"})
        prefix = template.split("placeholder", maxsplit=1)[0]

        self.assertTrue(path.startswith(prefix))
        token = path[len(prefix) :].rstrip("/")
        self.assertTrue(len(token) > 0)
        return path, token

    def test_both_routes_require_authentication(self):
        """Anonymous and invalid-token requests get 401 and send no email."""
        for route in SEND_ROUTES:
            with self.subTest(route=route, credentials="none"):
                response = self._post(route)
                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

            with self.subTest(route=route, credentials="invalid_token"):
                self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
                response = self._post(route)
                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
                self.client.credentials()

        self.assertEqual(len(mail.outbox), 0)

    def test_email_is_sent_only_to_the_current_user(self):
        """The email goes to the authenticated user, whatever the body says.

        A different account's email is submitted in the request body to prove
        it is ignored. The token inside the email must belong to the current
        user too.
        """
        other_user = self._create_user("otheruser")
        self._authenticate(self.user)

        for index, route in enumerate(SEND_ROUTES):
            with self.subTest(route=route):
                mail.outbox.clear()

                response = self._post(
                    route,
                    ip=f"198.51.100.{index + 1}",
                    data={"email": other_user.email},
                )

                self.assertEqual(
                    response.status_code, status.HTTP_200_OK, response.data
                )
                self.assertIn("details", response.data)
                self.assertEqual(len(mail.outbox), 1)
                self.assertEqual(mail.outbox[0].to, [self.user.email])

                _, token = self._confirm_path_and_token(mail.outbox[0])
                self.assertEqual(
                    str(SendActivationToken(token)["user_id"]), str(self.user.pk)
                )

    def test_email_contains_usable_confirmation_url(self):
        """The link in the email verifies the user when opened.

        The confirmation endpoint is public, so a fresh anonymous client is
        used to open it, the way a user clicking the link would.
        """
        self._authenticate(self.user)
        response = self._post("activation")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(mail.outbox), 1)

        path, _ = self._confirm_path_and_token(mail.outbox[0])

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_verified)

        confirm_response = APIClient().get(path)
        self.assertEqual(confirm_response.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()
        self.assertTrue(self.user.is_verified)
        self.assertTrue(self.user.is_active)

    def test_already_verified_user_rejected_and_no_email_sent(self):
        """Verified users get 400 with a ``details`` error and no email."""
        verified_user = self._create_user("verifieduser", is_verified=True)
        self._authenticate(verified_user)

        for index, route in enumerate(SEND_ROUTES):
            with self.subTest(route=route):
                response = self._post(route, ip=f"198.51.100.{index + 1}")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("details", response.data)

        self.assertEqual(len(mail.outbox), 0)

    def test_user_throttle_enforced_across_different_ips(self):
        """One account is limited to 3 emails per hour, even from new IPs.

        Every request uses a different IP, so only the per-user throttle can
        be the one that blocks the fourth request.
        """
        self._authenticate(self.user)

        for index in range(3):
            response = self._post("activation", ip=f"198.51.100.{index + 1}")
            self.assertEqual(response.status_code, status.HTTP_200_OK)

        blocked = self._post("activation", ip="203.0.113.200")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(len(mail.outbox), 3)

    def test_ip_throttle_enforced_across_different_users(self):
        """One IP is limited to 3 emails per hour, even for different users.

        Each request is authenticated as a different user, so only the per-IP
        throttle can block the fourth. This also proves the IP throttle does
        not skip authenticated requests. A different IP is not affected.
        """
        shared_ip = "198.51.100.50"

        for index in range(3):
            user = self._create_user(f"ipuser{index}")
            self._authenticate(user)
            response = self._post("activation", ip=shared_ip)
            self.assertEqual(response.status_code, status.HTTP_200_OK)

        fourth_user = self._create_user("ipuser3")
        self._authenticate(fourth_user)

        blocked = self._post("activation", ip=shared_ip)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(len(mail.outbox), 3)

        other_ip_response = self._post("activation", ip="203.0.113.50")
        self.assertEqual(other_ip_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 4)

    def test_send_and_resend_routes_share_the_same_user_limit(self):
        """Mixing the two routes still counts toward one per-user limit."""
        self._authenticate(self.user)
        routes = ["activation", "resend-activation", "activation"]

        for index, route in enumerate(routes):
            response = self._post(route, ip=f"198.51.100.{index + 1}")
            self.assertEqual(response.status_code, status.HTTP_200_OK)

        blocked = self._post("resend-activation", ip="203.0.113.201")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(len(mail.outbox), 3)


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-confirm-activation-throttle-tests",
        }
    }
)
class ConfirmActivationTest(TestCase):
    """Test activation link confirmation, idempotency, token errors, and IP throttle."""

    def setUp(self):
        """Create an unverified user and start with an empty cache."""
        self.client = APIClient()
        self.password = "StrongPassword123!"
        self.user = User.objects.create_user(
            username="confirmactuser",
            email="confirmact@example.com",
            password=self.password,
        )
        cache.clear()

    def tearDown(self):
        """Clear throttle state after each test."""
        cache.clear()

    def _confirm_url(self, token):
        """Return the confirmation URL for the given token string."""
        return reverse("activation-confirm", kwargs={"token": token})

    def _snapshot(self):
        """Return the test user's stored fields, except those allowed to change.

        ``is_verified`` is expected to change on confirmation and ``update_at``
        is an automatic timestamp, so both are left out. Every other stored
        field (password, email, flags, and so on) must stay identical.

        Returns:
            A dictionary mapping field names to their current database values.
        """
        self.user.refresh_from_db()
        ignored = {"is_verified", "update_at"}
        return {
            f.name: getattr(self.user, f.name)
            for f in User._meta.concrete_fields
            if f.name not in ignored
        }

    def test_valid_token_sets_is_verified_without_changing_is_active(self):
        """A valid token verifies the email and leaves ``is_active`` alone.

        An inactive user is used on purpose: if the view wrongly activated
        the account, ``is_active`` would flip to True and the test would fail.
        """
        inactive_user = User.objects.create_user(
            username="inactiveconfirmuser",
            email="inactiveconfirm@example.com",
            password=self.password,
            is_active=False,
            is_verified=False,
        )
        token = str(SendActivationToken.for_user(inactive_user))

        response = self.client.get(self._confirm_url(token))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        inactive_user.refresh_from_db()
        self.assertFalse(inactive_user.is_active)
        self.assertTrue(inactive_user.is_verified)

    def test_repeating_valid_confirmation_is_safe_and_preserves_data(self):
        """
        Confirming twice succeeds,
        changes only ``is_verified``,
        and the repeat writes nothing.

        The first request must not change any field except ``is_verified``.
        The second request must return 200 without calling ``save`` at all
        (``update_at`` cannot prove this, since the view saves with
        ``update_fields`` and ``auto_now`` is skipped).
        """
        token = str(SendActivationToken.for_user(self.user))
        before = self._snapshot()

        first = self.client.get(self._confirm_url(token))
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(self._snapshot(), before)
        self.assertTrue(self.user.is_verified)

        with patch.object(User, "save") as mock_save:
            second = self.client.get(self._confirm_url(token))

        self.assertEqual(second.status_code, status.HTTP_200_OK)
        mock_save.assert_not_called()
        self.assertEqual(self._snapshot(), before)
        self.assertTrue(self.user.is_verified)

    def test_invalid_expired_wrong_type_malformed_or_deleted_user_token_rejected(self):
        """Bad tokens get 400 with a ``details`` error and never verify the user.

        Cases: tampered signature, expired token, token of a deleted user,
        garbage strings, wrong token types (refresh, access, and password
        reset), and an activation token missing its ``user_id`` claim. After
        every case the user must still be unverified, so one wrongly accepted
        token is reported by its own case and not by a later one.
        """
        valid_token = str(SendActivationToken.for_user(self.user))

        header, payload, signature = valid_token.split(".")
        tampered_token = f"{header}.{payload}.{'A' * len(signature)}"

        expired_token_obj = SendActivationToken.for_user(self.user)
        expired_token_obj.set_exp(lifetime=timedelta(seconds=-10))
        expired_token = str(expired_token_obj)

        temp_user = User.objects.create_user(
            username="deletedactuser",
            email="deletedact@example.com",
            password=self.password,
            is_verified=False,
        )
        deleted_user_token = str(SendActivationToken.for_user(temp_user))
        temp_user.delete()

        bad_tokens = {
            "tampered_signature": tampered_token,
            "expired": expired_token,
            "deleted_user": deleted_user_token,
            "not_a_jwt": "not-a-jwt-token",
            "two_segments_only": "header.payload",
            "refresh_type": str(RefreshToken.for_user(self.user)),
            "access_type": str(AccessToken.for_user(self.user)),
            "password_reset_type": str(PasswordResetToken.for_user(self.user)),
            "missing_user_id_claim": str(SendActivationToken()),
        }

        for name, bad_token in bad_tokens.items():
            with self.subTest(case=name):
                resp = self.client.get(self._confirm_url(bad_token))
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("details", resp.data)

                self.user.refresh_from_db()
                self.assertFalse(self.user.is_verified)

    def test_public_endpoint_and_ip_throttle_rejects_excessive_attempts(self):
        """The endpoint is public and the 11th request from one IP gets 429.

        The client is anonymous, so ten 200 responses prove the endpoint needs
        no authentication. The first request verifies the user and the other
        nine get the "already verified" 200. The throttle then blocks the 11th.
        """
        token = str(SendActivationToken.for_user(self.user))
        url = self._confirm_url(token)
        ip = "198.51.100.88"

        limit = 10
        for _ in range(limit):
            resp = self.client.get(url, REMOTE_ADDR=ip)
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        blocked_resp = self.client.get(url, REMOTE_ADDR=ip)
        self.assertEqual(blocked_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
