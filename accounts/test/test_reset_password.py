import re
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient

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
        cache.clear()
        mail.outbox.clear()
    
    def test_same_generic_response_for_existing_and_unknown_accounts(self):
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