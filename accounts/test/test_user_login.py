from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

class LoginAndJWTTest(TestCase):
    def setUp(self):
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
        cache.clear()
        
    def _obtain_tokens(self, email=None, password=None):
        return self.client.post(
            self.login_url,
            {
                "email": email if email is not None else self.user.email,
                "password": password if password is not None else self.password,
            },
            format="json",
        )
        
    def test_valid_credentials_return_usable_token_pair(self):
        response = self._obtain_tokens()
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("refresh", response.data)
        self.assertIn("access", response.data)
        
        verify_resp = self.client.post(
            self.verify_url,
            {"token": response.data["access"]},
            format="json",
        )
        
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        
    def test_wrong_password_unknown_email_and_inactive_user_rejected(self):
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
            self.assertNotEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        ident_limited_resp = self.client.post(
            self.login_url,
            {"email": self.user.email, "password": "WrongPassword123!"},
            format="json",
            REMOTE_ADDR="10.0.0.5",
        )
        self.assertEqual(ident_limited_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)