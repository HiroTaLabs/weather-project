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