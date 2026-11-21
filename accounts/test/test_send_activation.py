import re
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.tokens import SendActivationToken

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

    