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